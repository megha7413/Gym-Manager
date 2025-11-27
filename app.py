from flask import Flask, render_template, redirect, url_for, request, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os
import io, csv

app = Flask(__name__)

# FIXED BASE DIR
base_dir = os.path.abspath(os.path.dirname(__file__))

# FIXED DATABASE URI
app.config['SECRET_KEY'] = 'dev-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(base_dir, 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'


# Models
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150))
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Member(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150))
    phone = db.Column(db.String(50))
    plan = db.Column(db.String(50))
    paid_amount = db.Column(db.Float, default=0.0)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# helper
def compute_end_date(start_date, plan):
    durations = {'weekly':7, '6months':183, 'yearly':365}
    days = durations.get(plan, 7)
    return start_date + timedelta(days=days)

def days_left(end_date):
    today = datetime.utcnow().date()
    if not end_date:
        return None
    delta = (end_date - today).days
    return delta

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        if not name or not email or not password:
            flash('Please fill all fields', 'danger')
            return redirect(url_for('signup'))
        existing = User.query.filter_by(email=email).first()
        if existing:
            flash('Email already registered', 'danger')
            return redirect(url_for('signup'))
        user = User(name=name, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Signup successful. Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash('Logged in successfully', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
        return redirect(url_for('login'))
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    members = Member.query.order_by(Member.created_at.desc()).all()
    data = []
    for m in members:
        dl = days_left(m.end_date) if m.end_date else None
        data.append({'member':m,'days_left':dl})
    return render_template('dashboard.html', members=data)

@app.route('/members/new', methods=['GET','POST'])
@login_required
def members_new():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        plan = request.form['plan']
        paid_amount = float(request.form.get('paid_amount') or 0)
        start_date_str = request.form.get('start_date')
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date() if start_date_str else datetime.utcnow().date()
        end_date = compute_end_date(start_date, plan)
        m = Member(name=name, email=email, phone=phone, plan=plan, paid_amount=paid_amount, start_date=start_date, end_date=end_date)
        db.session.add(m)
        db.session.commit()
        flash('Member added', 'success')
        return redirect(url_for('dashboard'))
    return render_template('members_form.html', member=None)

@app.route('/members/<int:id>/edit', methods=['GET','POST'])
@login_required
def members_edit(id):
    m = Member.query.get_or_404(id)
    if request.method == 'POST':
        m.name = request.form['name']
        m.email = request.form['email']
        m.phone = request.form['phone']
        m.plan = request.form['plan']
        m.paid_amount = float(request.form.get('paid_amount') or 0)
        start_date_str = request.form.get('start_date')
        m.start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date() if start_date_str else m.start_date
        m.end_date = compute_end_date(m.start_date, m.plan)
        db.session.commit()
        flash('Member updated', 'success')
        return redirect(url_for('dashboard'))
    return render_template('members_form.html', member=m)

@app.route('/members/<int:id>/delete', methods=['POST'])
@login_required
def members_delete(id):
    m = Member.query.get_or_404(id)
    db.session.delete(m)
    db.session.commit()
    flash('Member deleted', 'success')
    return redirect(url_for('dashboard'))

@app.route('/export/csv')
@login_required
def export_csv():
    members = Member.query.order_by(Member.created_at.desc()).all()
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['id','name','email','phone','plan','paid_amount','start_date','end_date','days_left'])
    for m in members:
        dl = days_left(m.end_date) if m.end_date else ''
        cw.writerow([m.id, m.name, m.email, m.phone, m.plan, m.paid_amount, m.start_date, m.end_date, dl])
    mem = io.BytesIO()
    mem.write(si.getvalue().encode('utf-8'))
    mem.seek(0)
    return send_file(mem, mimetype='text/csv', download_name='members.csv', as_attachment=True)

if __name__ == '__main__':
    # ensure data folder exists
    os.makedirs('data', exist_ok=True)

    # CREATE TABLES inside app context
    with app.app_context():
        db.create_all()

        # create default admin if not exists
        if not User.query.filter_by(email='admin@gym.com').first():
            u = User(name='Admin', email='admin@gym.com')
            u.set_password('admin123')
            db.session.add(u)
            db.session.commit()

    app.run(debug=True)
