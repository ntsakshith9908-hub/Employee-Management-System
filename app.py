
import os
from dotenv import load_dotenv
from flask import Flask, render_template, redirect, url_for, request, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

# Mail Configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv("MAIL_USERNAME")
app.config['MAIL_PASSWORD'] = os.getenv("MAIL_PASSWORD")
app.config['MAIL_DEFAULT_SENDER'] = os.getenv("MAIL_DEFAULT_SENDER")

mail = Mail(app)

# Token Serializer
s = URLSafeTimedSerializer(app.secret_key)


# Database Connection
def get_db_connection():
    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password=os.getenv("DB_PASSWORD"),
        database="employee_management"
    )
    return connection


@app.route('/test-db')
def test_db():
    connection = get_db_connection()
    if connection.is_connected():
        connection.close()
        return "MySQL Database Connected Successfully!"


# Registration
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == "POST":
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            flash("Passwords do not match!")
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            query = """
                INSERT INTO users (username, email, password)
                VALUES (%s, %s, %s)
            """
            cursor.execute(query, (username, email, hashed_password))
            connection.commit()

            flash("Registration successful! Please login.")
            return redirect(url_for('login'))

        except mysql.connector.IntegrityError:
            connection.rollback()
            flash("Email already exists!")

        finally:
            cursor.close()
            connection.close()

    return render_template('register.html')


# Home
@app.route('/')
def home():
    return render_template('home.html')


# About
@app.route('/about')
def about():
    return render_template('about.html')


# Contact
@app.route('/contact')
def contact():
    return render_template('contact.html')


# Forgot Password
@app.route('/forgot-password')
def forgot_password():
    return render_template('forgot_password.html')


# Send Password Reset Link
@app.route('/send-reset-link', methods=['POST'])
def send_reset_link():
    email = request.form['email'].strip()

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT id FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()

        if user:
            token = s.dumps(email, salt='password-reset-salt')

            reset_link = url_for(
                'reset_password',
                token=token,
                _external=True
            )

            msg = Message(
                subject="Password Reset Request",
                recipients=[email]
            )

            msg.body = (
                "You requested a password reset for your account.\n\n"
                f"Use this link to reset your password: {reset_link}\n\n"
                "This link expires in 30 minutes. If you did not request "
                "this change, you can ignore this email."
            )

            mail.send(msg)

        flash("If your email is registered, a password reset link will be sent.")

    except Exception as e:
        print("Reset email error:", e)
        flash("Unable to process your request right now. Please try again.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('login'))


# Reset Password
@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    print("RESET PASSWORD ROUTE CALLED")
    try:
        email = s.loads(
            token,
            salt='password-reset-salt',
            max_age=1800
        )

    except SignatureExpired:
        flash("This password reset link has expired. Please request a new one.")
        return redirect(url_for('forgot_password'))

    except BadSignature:
        flash("This password reset link is invalid. Please request a new one.")
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        print("NEW PASSWORD FORM SUBMITTED")
        new_password = request.form['password']
        confirm_password = request.form['confirm_password']

        if new_password != confirm_password:
            flash("Passwords do not match.")
            return render_template('reset_password.html', token=token)

        if len(new_password) < 6:
            flash("Password must be at least 8 characters long.")
            return render_template('reset_password.html', token=token)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            hashed_password = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE users SET password = %s WHERE email = %s",
                (hashed_password, email)
            )

            connection.commit()

            print("Password update executed for:", email)
            print("Rows updated:", cursor.rowcount)

            if cursor.rowcount == 0:
                flash("Account not found. Please request a new reset link.")
                return redirect(url_for('forgot_password'))

            flash("Your password has been reset successfully. Please log in.")
            return redirect(url_for('login'))

        except Exception as e:
            connection.rollback()
            print("Password update error:", e)
            flash("Unable to reset your password. Please try again.")

        finally:
            cursor.close()
            connection.close()

    return render_template('reset_password.html', token=token)


# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        print("LOGIN POST REQUEST RECEIVED")

        email = request.form['email']
        password = request.form['password']

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = "SELECT * FROM users WHERE email = %s"
        cursor.execute(query, (email,))
        user = cursor.fetchone()

        cursor.close()
        connection.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']

            return redirect(url_for('dashboard'))

        else:
            flash("Invalid email or password!")
            return redirect(url_for('login'))

    return render_template('login.html')


# Dashboard
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Total employees
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM employees
        WHERE user_id = %s
    """, (session['user_id'],))
    total_employees = cursor.fetchone()['total']

    # Total departments
    cursor.execute("""
        SELECT COUNT(DISTINCT department) AS total
        FROM employees
        WHERE user_id = %s
    """, (session['user_id'],))
    total_departments = cursor.fetchone()['total']

    # Total registered admins
    cursor.execute("SELECT COUNT(*) AS total FROM users")
    total_admins = cursor.fetchone()['total']

    # Employees added in the last 30 days
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM employees
        WHERE user_id = %s
        AND created_at >= NOW() - INTERVAL 30 DAY
    """, (session['user_id'],))
    recently_added = cursor.fetchone()['total']

    cursor.close()
    connection.close()

    return render_template(
        'dashboard.html',
        total_employees=total_employees,
        total_departments=total_departments,
        total_admins=total_admins,
        recently_added=recently_added
    )


# Add Employee
@app.route('/add-employee', methods=['GET', 'POST'])
def add_employee():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone_no = request.form['phone_no']
        department = request.form['department']
        designation = request.form['designation']
        salary = request.form['salary']
        joining_date = request.form['joining_date']

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            query = """
                INSERT INTO employees
                (user_id, name, email, phone_no, department,
                 designation, salary, joining_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(query, (
                session['user_id'],
                name,
                email,
                phone_no,
                department,
                designation,
                salary,
                joining_date
            ))

            connection.commit()

            flash("Employee added successfully!")
            return redirect(url_for('dashboard'))

        except mysql.connector.IntegrityError:
            connection.rollback()
            flash("Employee email already exists!")

        finally:
            cursor.close()
            connection.close()

    return render_template('add_employee.html')


# View Employees
@app.route('/view-employees')
def view_employees():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT * FROM employees
        WHERE user_id = %s
        ORDER BY id DESC
    """

    cursor.execute(query, (session['user_id'],))
    employees = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template('view_employee.html', employees=employees)


# Edit Employee
@app.route('/edit_employee/<int:employee_id>', methods=['GET', 'POST'])
def edit_employee(employee_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Fetch employee belonging to the logged-in admin
    cursor.execute("""
        SELECT * FROM employees
        WHERE id = %s AND user_id = %s
    """, (employee_id, session['user_id']))

    employee = cursor.fetchone()

    if employee is None:
        cursor.close()
        connection.close()
        flash("Employee not found!")
        return redirect(url_for('view_employees'))

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone_no = request.form['phone_no']
        department = request.form['department']
        designation = request.form['designation']
        salary = request.form['salary']
        joining_date = request.form['joining_date']

        try:
            cursor.execute("""
                UPDATE employees
                SET name = %s,
                    email = %s,
                    phone_no = %s,
                    department = %s,
                    designation = %s,
                    salary = %s,
                    joining_date = %s
                WHERE id = %s AND user_id = %s
            """, (
                name,
                email,
                phone_no,
                department,
                designation,
                salary,
                joining_date,
                employee_id,
                session['user_id']
            ))

            connection.commit()

            flash("Employee details updated successfully!")
            return redirect(url_for('view_employees'))

        except mysql.connector.IntegrityError:
            connection.rollback()
            flash("This email address is already assigned to another employee.")

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for("edit_employee", employee_id=employee_id))

    cursor.close()
    connection.close()

    return render_template("edit_employee.html", employee=employee)


# Delete Employee
@app.route('/delete-employee/<int:employee_id>', methods=['POST'])
def delete_employee(employee_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM employees
        WHERE id = %s AND user_id = %s
    """, (employee_id, session['user_id']))

    connection.commit()

    if cursor.rowcount > 0:
        flash("Employee deleted successfully!")
    else:
        flash("Employee not found!")

    cursor.close()
    connection.close()

    return redirect(url_for("view_employees"))


# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash("You have logged out successfully!")
    return redirect(url_for('login'))


if __name__ == '__main__':
    app.run(debug=True)
