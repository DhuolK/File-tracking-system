from flask import Blueprint, render_template, redirect, url_for, request, session, flash, g
from models.user_model import UserModel
from database.db import get_db
import functools

auth_bp = Blueprint('auth', __name__)

def login_required(view):
    """
    Decorator that checks if a user is logged in.
    Redirects to the login page if not.
    """
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if session.get('user_id') is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for('auth.login'))
        return view(**kwargs)
    return wrapped_view

def role_required(roles):
    """
    Decorator that checks if a logged-in user has the required roles.
    Takes a list of roles e.g. ['Admin', 'Staff', 'User'].
    """
    def decorator(view):
        @functools.wraps(view)
        def wrapped_view(**kwargs):
            user_role = session.get('user_role')
            if not user_role or user_role not in roles:
                flash("Unauthorized: You do not have permission to view this page.", "danger")
                return redirect(url_for('dashboard.view_dashboard'))
            return view(**kwargs)
        return wrapped_view
    return decorator

@auth_bp.before_app_request
def load_logged_in_user():
    """
    Loads the currently logged-in user into Flask's application context 'g'.
    Makes 'g.user' accessible in all templates and routes.
    """
    user_id = session.get('user_id')
    if user_id is None:
        g.user = None
    else:
        g.user = UserModel.find_by_id(user_id)

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """
    Handles user registration.
    Fetches the pre-seeded schools/departments list for dynamic UI drop-downs.
    """
    if session.get('user_id'):
        return redirect(url_for('dashboard.view_dashboard'))

    db = get_db()
    
    # Retrieve pre-seeded departments from the database
    # Group by school to make an elegant, grouped dropdown in HTML!
    departments_by_school = {}
    try:
        if db is not None:
            depts = list(db.departments.find({}))
            for d in depts:
                school = d.get('school', 'Other')
                dept_name = d.get('name')
                if school not in departments_by_school:
                    departments_by_school[school] = []
                departments_by_school[school].append(dept_name)
    except Exception as e:
        print(f"Error fetching departments for registration form: {e}")

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        department = request.form.get('department', '')
        staff_id = request.form.get('staff_id', '').strip()
        position = request.form.get('position', '').strip()
        phone_number = request.form.get('phone_number', '').strip()

        # Input validation
        error = None
        if not username or not email or not password or not department:
            error = "All fields are required."
        elif password != confirm_password:
            error = "Passwords do not match."
        elif len(password) < 6:
            error = "Password must be at least 6 characters long."
        elif UserModel.find_by_email(email):
            error = f"Email '{email}' is already registered."
        elif UserModel.find_by_username(username):
            error = f"Username '{username}' is already taken."

        if error is None:
            # Determine school from department
            school = "Other"
            for s, depts in departments_by_school.items():
                if department in depts:
                    school = s
                    break
                    
            try:
                # Public self-registration creates a regular User account (Approval Level 1)
                UserModel.create_user(username, email, password, 'User', department, staff_id=staff_id, school=school, position='User', approval_rank=1, phone_number=phone_number)
                flash("Registration successful! You can now log in.", "success")
                return redirect(url_for('auth.login'))
            except Exception as e:
                error = f"Registration failed: {str(e)}"
                
        flash(error, "danger")

    return render_template('register.html', departments_by_school=departments_by_school)

@auth_bp.route('/admin/users', methods=['GET', 'POST'])
@login_required
@role_required(['Admin'])
def manage_users():
    """
    Admin-only staff user management.
    Allows system administrators to create staff accounts and review existing users.
    """
    db = get_db()
    departments_by_school = {}
    try:
        if db is not None:
            depts = list(db.departments.find({}))
            for d in depts:
                school = d.get('school', 'Other')
                dept_name = d.get('name')
                if school not in departments_by_school:
                    departments_by_school[school] = []
                departments_by_school[school].append(dept_name)
    except Exception as e:
        print(f"Error fetching departments for admin user management: {e}")

    user_list = UserModel.get_all_users()
    staff_accounts = [u for u in user_list if u.get('role') in ['Staff', 'Admin']]
    student_accounts = [u for u in user_list if u.get('role') == 'User']

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        position = request.form.get('position', '').strip()
        department = request.form.get('department', '')
        staff_id = request.form.get('staff_id', '').strip()
        phone_number = request.form.get('phone_number', '').strip()

        error = None
        if not username or not email or not password or not position or not department:
            error = "All fields are required for staff account creation."
        elif password != confirm_password:
            error = "Passwords do not match."
        elif len(password) < 6:
            error = "Password must be at least 6 characters long."
        elif position not in ['Lecturer', 'HOD', 'Dean', 'VC', 'Other']:
            error = "Invalid staff position selected."
        elif UserModel.find_by_email(email):
            error = f"Email '{email}' is already registered."
        elif UserModel.find_by_username(username):
            error = f"Username '{username}' is already taken."

        if error is None:
            school = "Other"
            for s, depts in departments_by_school.items():
                if department in depts:
                    school = s
                    break

            try:
                position_rank = {
                    'Lecturer': 1,
                    'HOD': 3,
                    'Dean': 4,
                    'VC': 5,
                    'Other': 1
                }
                approval_rank = position_rank.get(position, 1)
                UserModel.create_user(
                    username,
                    email,
                    password,
                    'Staff',
                    department,
                    staff_id=staff_id,
                    school=school,
                    position=position,
                    approval_rank=approval_rank,
                    phone_number=phone_number
                )
                flash(f"Staff account '{username}' created successfully.", "success")
                return redirect(url_for('auth.manage_users'))
            except Exception as e:
                error = f"Failed to create staff account: {str(e)}"

        flash(error, "danger")

    return render_template('admin_users.html', departments_by_school=departments_by_school, staff_accounts=staff_accounts, student_accounts=student_accounts)

@auth_bp.route('/admin/user/<user_id>/status', methods=['POST'])
@login_required
@role_required(['Admin'])
def update_user_status(user_id):
    status_action = request.form.get('status_action', '')
    if status_action not in ['Suspend', 'Activate', 'Delete']:
        flash('Invalid account action.', 'danger')
        return redirect(url_for('auth.manage_users'))

    new_status = 'Deleted' if status_action == 'Delete' else 'Suspended' if status_action == 'Suspend' else 'Active'
    try:
        modified = UserModel.update_status(user_id, new_status)
        if modified:
            flash(f"Account status changed to '{new_status}'.", 'success')
        else:
            flash('No changes were made to the account.', 'warning')
    except Exception as e:
        flash(f'Failed to update account status: {str(e)}', 'danger')

    return redirect(url_for('auth.manage_users'))

@auth_bp.route('/admin/user/<username>/activity')
@login_required
@role_required(['Admin'])
def view_user_activity(username):
    activity = UserModel.get_user_activity_summary(username)
    return render_template('user_activity.html', username=username, activity=activity)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """
    Handles user login authentication.
    """
    if session.get('user_id'):
        return redirect(url_for('dashboard.view_dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        error = None
        user = UserModel.find_by_email(email)

        if user is None:
            error = "Invalid email or password."
        elif not UserModel.verify_password(user['hashed_password'], password):
            error = "Invalid email or password."

        if error is None:
            # Login success: establish session state
            session.clear()
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['user_role'] = user['role']
            session['user_department'] = user['department']
            
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect(url_for('dashboard.view_dashboard'))

        flash(error, "danger")

    return render_template('login.html')

@auth_bp.route('/logout')
def logout():
    """
    Logs out the user and clears all session keys.
    """
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for('auth.login'))
