from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from datetime import datetime, timedelta
import pytz
from functools import wraps

app = Flask(__name__)
app.secret_key = 'super_secret_key'

GYM_SLOTS = ["05:00", "06:30", "08:00", "09:30", "11:00", "12:30", "14:00", "15:30", "17:00", "18:30", "20:00", "21:30", "23:00"]
WEEKDAYS = ["شنبه", "یک‌شنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]
UNITS = ["1", "2", "3", "4", "5", "6"]

def get_iran_now():
    return datetime.now(pytz.timezone('Asia/Tehran'))

def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gm > 2:
        gy2 = gy + 1
    else:
        gy2 = gy
    days = 355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd

def date_to_jalali_str(date_str):
    try:
        dt = datetime.strptime(date_str, '%Y-%m-%d')
        jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
        return f"{jy}/{jm:02d}/{jd:02d}"
    except:
        return date_str

def init_db():
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS reservations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL, unit TEXT NOT NULL, facility TEXT NOT NULL,
                  date TEXT NOT NULL, time TEXT NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings
                 (key TEXT PRIMARY KEY, value TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS blocked_slots
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  date TEXT NOT NULL, time TEXT NOT NULL, reason TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS feedback
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  message TEXT NOT NULL,
                  created_at TEXT NOT NULL)''')
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('admin_password', 'admin123')")
    conn.commit()
    conn.close()

init_db()

def get_week_dates(offset=0):
    today = get_iran_now()
    saturday = today - timedelta(days=(today.weekday() - 5) % 7) + timedelta(weeks=offset)
    week_dates = []
    for i in range(7):
        day = saturday + timedelta(days=i)
        jy, jm, jd = gregorian_to_jalali(day.year, day.month, day.day)
        week_dates.append({
            'date': day.strftime('%Y-%m-%d'),
            'day_name': WEEKDAYS[i],
            'day_num': f"{jm:02d}/{jd:02d}"
        })
    return week_dates

def get_all_future_dates(weeks=4):
    all_dates = []
    for w in range(weeks):
        all_dates.extend(get_week_dates(w))
    return all_dates

@app.route('/select-device')
def select_device():
    return render_template('device.html')

@app.route('/set-device/<device>')
def set_device(device):
    session['device'] = device
    return redirect(url_for('index'))

@app.route('/', methods=['GET', 'POST'])
def index():
    if 'device' not in session:
        return redirect(url_for('select_device'))

    week_offset = int(request.args.get('week', 0))
    
    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'feedback':
            message = request.form.get('message', '').strip()
            if message:
                conn = sqlite3.connect('reservations.db')
                c = conn.cursor()
                c.execute("INSERT INTO feedback (message, created_at) VALUES (?, ?)", (message, get_iran_now().strftime('%Y-%m-%d %H:%M')))
                conn.commit()
                conn.close()
                flash('انتقاد شما با موفقیت ثبت شد. سپاسگزاریم!', 'success')
            else:
                flash('لطفاً متن انتقاد را وارد کنید.', 'error')
            return redirect(url_for('index', week=week_offset))

        name = request.form['name']
        unit = request.form['unit'].strip()
        
        if unit not in UNITS:
            flash('شماره واحد باید بین ۱ تا ۶ باشد.', 'error')
            return redirect(url_for('index', week=week_offset))

        facility = request.form['facility']
        date = request.form['date']

        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()

        if action == 'cancel_user':
            res_id = request.form['res_id']
            c.execute("DELETE FROM reservations WHERE id=? AND unit=?", (res_id, unit))
            conn.commit()
            flash('رزرو شما با موفقیت لغو شد.', 'success')
            conn.close()
            return redirect(url_for('index'))

        if facility == 'hall':
            start_hour, start_minute = request.form.get('start_hour'), request.form.get('start_minute')
            end_hour, end_minute = request.form.get('end_hour'), request.form.get('end_minute')
            time = f"{start_hour}:{start_minute} تا {end_hour}:{end_minute}"
            c.execute("SELECT * FROM reservations WHERE facility=? AND date=? AND time=?", (facility, date, time))
            if c.fetchone():
                flash('این سانس قبلاً رزرو شده است.', 'error')
            else:
                c.execute("INSERT INTO reservations (name, unit, facility, date, time) VALUES (?, ?, ?, ?, ?)", (name, unit, facility, date, time))
                conn.commit()
                flash('رزرو شما با موفقیت ثبت شد!', 'success')
        else:
            time = request.form.get('gym_slot')
            sessions = int(request.form.get('sessions', 1))
            c.execute("SELECT * FROM blocked_slots WHERE date=? AND time=?", (date, time))
            if c.fetchone():
                flash('این سانس توسط مدیر قفل شده است.', 'error')
                conn.close()
                return redirect(url_for('index', week=week_offset))
            
            dates_to_book = []
            current_date = datetime.strptime(date, '%Y-%m-%d')
            for i in range(sessions):
                target_date = (current_date + timedelta(weeks=i)).strftime('%Y-%m-%d')
                c.execute("SELECT * FROM reservations WHERE facility='gym' AND date=? AND time=?", (target_date, time))
                if c.fetchone():
                    flash(f'سانس {target_date} ساعت {time} قبلاً رزرو شده است.', 'error')
                    conn.close()
                    return redirect(url_for('index', week=week_offset))
                c.execute("SELECT * FROM blocked_slots WHERE date=? AND time=?", (target_date, time))
                if c.fetchone():
                    flash(f'سانس {target_date} ساعت {time} توسط مدیر قفل شده است.', 'error')
                    conn.close()
                    return redirect(url_for('index', week=week_offset))
                dates_to_book.append(target_date)
            
            for target_date in dates_to_book:
                c.execute("INSERT INTO reservations (name, unit, facility, date, time) VALUES (?, ?, ?, ?, ?)", (name, unit, 'gym', target_date, time))
            conn.commit()
            flash(f'{sessions} جلسه با موفقیت ثبت شد!', 'success')
        conn.close()
        return redirect(url_for('index', week=week_offset))

    week_dates = get_week_dates(week_offset)
    all_dates = get_all_future_dates(4)
    today_str = get_iran_now().strftime('%Y-%m-%d')
    
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("SELECT date, time, facility, unit FROM reservations WHERE date >= ? AND date <= ?", (week_dates[0]['date'], week_dates[-1]['date']))
    booked_data = {}
    for date, time, facility, unit in c.fetchall():
        if date not in booked_data:
            booked_data[date] = {}
        if facility not in booked_data[date]:
            booked_data[date][facility] = {}
        booked_data[date][facility][time] = unit

    c.execute("SELECT date, time FROM blocked_slots WHERE date >= ? AND date <= ?", (week_dates[0]['date'], week_dates[-1]['date']))
    blocked_data = {}
    for date, time in c.fetchall():
        if date not in blocked_data:
            blocked_data[date] = []
        blocked_data[date].append(time)

    c.execute("SELECT facility, date, time, name, unit FROM reservations WHERE date >= ? ORDER BY date, time", (today_str,))
    all_reservations_raw = c.fetchall()
    all_reservations = [(r[0], date_to_jalali_str(r[1]), r[2], r[3], r[4]) for r in all_reservations_raw]
    
    c.execute("SELECT date, time FROM reservations WHERE facility='hall' AND date >= ?", (today_str,))
    hall_reservations_raw = c.fetchall()
    hall_reservations = [(date_to_jalali_str(r[0]), r[1]) for r in hall_reservations_raw]
    
    user_reservations = []
    search_unit = request.args.get('search_unit')
    if search_unit and search_unit in UNITS:
        c.execute("SELECT id, facility, date, time FROM reservations WHERE unit=? AND date >= ?", (search_unit, today_str))
        user_reservations_raw = c.fetchall()
        user_reservations = [(r[0], r[1], date_to_jalali_str(r[2]), r[3]) for r in user_reservations_raw]
    
    conn.close()

    return render_template('index.html', week_dates=week_dates, all_dates=all_dates, gym_slots=GYM_SLOTS, units=UNITS, booked_data=booked_data, blocked_data=blocked_data, today=today_str, user_reservations=user_reservations, search_unit=search_unit, week_offset=week_offset, hall_reservations=hall_reservations, all_reservations=all_reservations, device=session.get('device'))

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()
        c.execute("SELECT value FROM settings WHERE key='admin_password'")
        pwd = c.fetchone()[0]
        conn.close()
        if request.form['password'] == pwd:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        flash('رمز عبور اشتباه است', 'error')
    return render_template('login.html')

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    week_offset = int(request.args.get('week', 0))
    week_dates = get_week_dates(week_offset)
    today_str = get_iran_now().strftime('%Y-%m-%d')
    
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("SELECT id, name, unit, facility, date, time FROM reservations ORDER BY date DESC, time")
    reservations_raw = c.fetchall()
    reservations = [(r[0], r[1], r[2], r[3], date_to_jalali_str(r[4]), r[5]) for r in reservations_raw]
    
    c.execute("SELECT id, date, time, reason FROM blocked_slots ORDER BY date, time")
    blocked_raw = c.fetchall()
    blocked = [(b[0], date_to_jalali_str(b[1]), b[2], b[3]) for b in blocked_raw]
    
    c.execute("SELECT id, message, created_at FROM feedback ORDER BY created_at DESC")
    feedbacks = c.fetchall()
    
    c.execute("SELECT date, time, facility, unit FROM reservations WHERE date >= ? AND date <= ?", (week_dates[0]['date'], week_dates[-1]['date']))
    booked_data = {}
    for date, time, facility, unit in c.fetchall():
        if date not in booked_data:
            booked_data[date] = {}
        if facility not in booked_data[date]:
            booked_data[date][facility] = {}
        booked_data[date][facility][time] = unit

    c.execute("SELECT date, time FROM blocked_slots WHERE date >= ? AND date <= ?", (week_dates[0]['date'], week_dates[-1]['date']))
    blocked_data = {}
    for date, time in c.fetchall():
        if date not in blocked_data:
            blocked_data[date] = []
        blocked_data[date].append(time)
    
    conn.close()
    
    all_weeks = get_all_future_dates(4)
    
    return render_template('admin.html', reservations=reservations, blocked=blocked, feedbacks=feedbacks, week_dates=week_dates, all_weeks=all_weeks, gym_slots=GYM_SLOTS, booked_data=booked_data, blocked_data=blocked_data, today=today_str, week_offset=week_offset)

@app.route('/admin/block', methods=['POST'])
@login_required
def admin_block():
    date = request.form['block_date']
    time = request.form['block_time']
    reason = request.form.get('reason', '')
    if date and time:
        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()
        c.execute("INSERT INTO blocked_slots (date, time, reason) VALUES (?, ?, ?)", (date, time, reason))
        conn.commit()
        conn.close()
        flash('سانس با موفقیت قفل شد.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/toggle_block', methods=['POST'])
@login_required
def admin_toggle_block():
    date = request.form['date']
    time = request.form['time']
    week_offset = request.form.get('week_offset', 0)
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("SELECT id FROM blocked_slots WHERE date=? AND time=?", (date, time))
    existing = c.fetchone()
    if existing:
        c.execute("DELETE FROM blocked_slots WHERE id=?", (existing[0],))
        flash('قفل سانس باز شد.', 'success')
    else:
        c.execute("INSERT INTO blocked_slots (date, time, reason) VALUES (?, ?, ?)", (date, time, 'قفل توسط مدیر'))
        flash('سانس با موفقیت قفل شد.', 'success')
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard', week=week_offset))

@app.route('/admin/bulk_block', methods=['POST'])
@login_required
def admin_bulk_block():
    time = request.form['bulk_time']
    dates = request.form.getlist('bulk_dates')
    week_offset = request.form.get('week_offset', 0)
    if time and dates:
        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()
        count = 0
        for date in dates:
            c.execute("SELECT id FROM blocked_slots WHERE date=? AND time=?", (date, time))
            if not c.fetchone():
                c.execute("INSERT INTO blocked_slots (date, time, reason) VALUES (?, ?, ?)", (date, time, 'قفل گروهی'))
                count += 1
        conn.commit()
        conn.close()
        flash(f'{count} سانس با موفقیت قفل شد.', 'success')
    return redirect(url_for('admin_dashboard', week=week_offset))

@app.route('/admin/action/<action>/<int:id>')
@login_required
def admin_action(action, id):
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    if action == 'delete':
        c.execute("DELETE FROM reservations WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash('عملیات انجام شد.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_feedback/<int:id>')
@login_required
def admin_delete_feedback(id):
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("DELETE FROM feedback WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash('انتقاد حذف شد.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/change_password', methods=['POST'])
@login_required
def change_password():
    new_pass = request.form['new_password']
    if new_pass:
        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()
        c.execute("UPDATE settings SET value=? WHERE key='admin_password'", (new_pass,))
        conn.commit()
        conn.close()
        flash('رمز عبور تغییر کرد.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
