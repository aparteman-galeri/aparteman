from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

app = Flask(__name__)
app.secret_key = 'super_secret_key'
ADMIN_PASSWORD = "admin123"

GYM_SLOTS = ["08:00", "09:30", "11:00", "12:30", "14:00", "15:30", "17:00", "18:30", "20:00", "21:30"]
WEEKDAYS = ["شنبه", "یک‌شنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]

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

def init_db():
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS reservations
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL, unit TEXT NOT NULL, facility TEXT NOT NULL,
                  date TEXT NOT NULL, time TEXT NOT NULL)''')
    conn.commit()
    conn.close()

init_db()

def get_week_dates():
    today = datetime.now()
    saturday = today - timedelta(days=(today.weekday() - 5) % 7)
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

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form['name']
        unit = request.form['unit']
        facility = request.form['facility']
        date = request.form['date']
        
        if facility == 'hall':
            start_hour = request.form.get('start_hour')
            start_minute = request.form.get('start_minute')
            end_hour = request.form.get('end_hour')
            end_minute = request.form.get('end_minute')
            if all([start_hour, start_minute, end_hour, end_minute]):
                time = f"{start_hour}:{start_minute} تا {end_hour}:{end_minute}"
            else:
                flash('لطفا ساعت شروع و پایان را انتخاب کنید.', 'error')
                return redirect(url_for('index'))
        else:
            time = request.form.get('gym_slot')
            if not time:
                flash('لطفا سانس مورد نظر را انتخاب کنید.', 'error')
                return redirect(url_for('index'))

        conn = sqlite3.connect('reservations.db')
        c = conn.cursor()
        c.execute("SELECT * FROM reservations WHERE facility=? AND date=? AND time=?", (facility, date, time))
        if c.fetchone():
            flash('این سانس قبلاً رزرو شده است.', 'error')
        else:
            c.execute("INSERT INTO reservations (name, unit, facility, date, time) VALUES (?, ?, ?, ?, ?)", (name, unit, facility, date, time))
            conn.commit()
            flash('رزرو شما با موفقیت ثبت شد!', 'success')
        conn.close()
        return redirect(url_for('index'))

    week_dates = get_week_dates()
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("SELECT date, time, facility FROM reservations WHERE date >= ? AND date <= ?", (week_dates[0]['date'], week_dates[-1]['date']))
    booked_data = {}
    for date, time, facility in c.fetchall():
        if date not in booked_data:
            booked_data[date] = {}
        if facility not in booked_data[date]:
            booked_data[date][facility] = []
        booked_data[date][facility].append(time)
    conn.close()

    return render_template('index.html', week_dates=week_dates, gym_slots=GYM_SLOTS, booked_data=booked_data, today=today_str)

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
        if request.form['password'] == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        flash('رمز عبور اشتباه است', 'error')
    return render_template('login.html')

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("SELECT id, name, unit, facility, date, time FROM reservations ORDER BY date DESC, time")
    reservations = c.fetchall()
    conn.close()
    return render_template('admin.html', reservations=reservations)

@app.route('/admin/delete/<int:id>')
@login_required
def delete_reservation(id):
    conn = sqlite3.connect('reservations.db')
    c = conn.cursor()
    c.execute("DELETE FROM reservations WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash('رزرو با موفقیت لغو شد.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)