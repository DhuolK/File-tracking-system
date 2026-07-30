import os
import uuid
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, g
from werkzeug.utils import secure_filename
from routes.auth_routes import login_required, role_required
from models.file_model import FileModel
from models.request_model import RequestModel
from database.db import get_db
from config import Config

file_bp = Blueprint('file', __name__)

@file_bp.route('/files/new', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Staff', 'User'])
def register_file():
    """
    Registers a new physical or digital file into the system.

    Authorization (school/university context):
    Admin, Staff, and User roles may register files.
    This distributed-entry design avoids bottlenecking every registration
    through a central office in an institution that generates a high daily
    volume of physical files across many units. Two safeguards protect it:
      1. Staff and User accounts are locked to their own department (set below
         from session['user_department'], ignoring any submitted value),
         so a user cannot create a file under another unit's custody.
      2. Admin can register for ANY department, providing central oversight
         and backstop for missed entries.
    """
    db = get_db()
    if db is None:
        flash("Database offline. Cannot register file.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    role = session.get('user_role')
    user_dept = session.get('user_department')

    # Fetch departments and build school->department lookup
    departments_by_school = {}
    department_school = {}
    try:
        depts = list(db.departments.find({}))
        for d in depts:
            school = d.get('school', 'Other')
            dept_name = d.get('name')
            if school not in departments_by_school:
                departments_by_school[school] = []
            departments_by_school[school].append(dept_name)
            department_school[dept_name] = school
    except Exception as e:
        print(f"Error fetching departments for registration: {e}")

    # Fetch registered staff users for assignment dropdown
    staff_users = []
    try:
        staff_users = list(db.users.find({}, {"username": 1, "department": 1, "role": 1, "_id": 0}))
    except Exception as e:
        print(f"Error fetching staff users for registration form: {e}")

    selected_school = None
    selected_department = None
    auto_file_number = FileModel.generate_unique_file_number()

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        student_admission_number = request.form.get('student_admission_number', '').strip().upper()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', 'General Admin').strip()
        format_type = request.form.get('format_type', 'Physical').strip()
        urgency = request.form.get('urgency', 'Low').strip()
        upload_file = request.files.get('attachment')

        if role == 'Admin':
            selected_school = request.form.get('school_select', '').strip()
            selected_department = request.form.get('dept_select', '').strip()
            assigned_staff = request.form.get('staff_select', '').strip()
        else:
            selected_department = user_dept
            selected_school = department_school.get(user_dept, 'Other')
            assigned_staff = request.form.get('staff_select', '').strip()

        originating_dept = selected_department
        file_number = request.form.get('file_number', auto_file_number).strip().upper() or auto_file_number

        # Validation
        error = None
        if not title or not student_admission_number or not originating_dept or not description or not assigned_staff:
            error = "File name, Admission Number, Custodial Unit, Assigned Staff, and Description are required."
        elif selected_school and selected_department and department_school.get(selected_department) != selected_school:
            error = "Selected department does not match the chosen school."
        elif not any(user['username'] == assigned_staff and user['department'] == originating_dept for user in staff_users):
            error = "Assigned staff must be a valid registered staff member for the chosen department."

        attachment_filename = None
        if upload_file and upload_file.filename:
            try:
                os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
                original_filename = secure_filename(upload_file.filename)
                name, ext = os.path.splitext(original_filename)
                unique_filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"
                upload_path = os.path.join(Config.UPLOAD_FOLDER, unique_filename)
                upload_file.save(upload_path)
                attachment_filename = unique_filename
            except Exception as e:
                error = f"Failed to save attachment: {str(e)}"

        if error is None:
            try:
                username = session.get('username')
                file_id = FileModel.create_file(
                    title,
                    file_number,
                    originating_dept,
                    description,
                    username,
                    student_admission_number=student_admission_number,
                    assigned_staff=assigned_staff,
                    attachment_filename=attachment_filename,
                    category=category,
                    format_type=format_type,
                    urgency=urgency
                )
                flash(f"File successfully registered! Generated System ID: {file_id} and file number: {file_number}", "success")
                return redirect(url_for('dashboard.view_dashboard'))
            except Exception as e:
                error = f"Failed to register file: {str(e)}"

        flash(error, "danger")

    return render_template(
        'create_file.html',
        departments_by_school=departments_by_school,
        department_school=department_school,
        staff_users=staff_users,
        selected_school=selected_school,
        selected_department=selected_department,
        auto_file_number=auto_file_number,
        user_role=role,
        user_department=user_dept
    )

@file_bp.route('/files/transfer/<file_id>', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Staff'])
def transfer_file(file_id):
    """
    Initiates a department-to-department custody transfer.
    Verifies that the initiating user belongs to the department currently holding active custody.
    """
    db = get_db()
    if db is None:
        flash("Database connection offline.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    file_doc = FileModel.find_by_file_id(file_id)
    if not file_doc:
        flash("File not found.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    user_dept = session.get('user_department')
    role = session.get('user_role')

    # Security check: only the department currently holding active custody can transfer the file
    if role != 'Admin' and file_doc['current_location'] != user_dept:
        flash(f"Access Denied: Your department ('{user_dept}') does not have custody of this file. It is currently at '{file_doc['current_location']}'.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    if file_doc['status'] == 'In Transit':
        flash("This file is already in transit. Awaiting receiver acceptance.", "warning")
        return redirect(url_for('dashboard.view_dashboard'))

    # Fetch active Staff and Admin users for transfer destination
    users_by_dept = {}
    try:
        # Exclude users in the file's current location to prevent transferring to oneself/same dept
        staff_users = list(db.users.find({
            "role": {"$in": ["Staff", "Admin"]},
            "department": {"$ne": file_doc['current_location']}
        }))
        for u in staff_users:
            dept = u.get('department', 'Other')
            if dept not in users_by_dept:
                users_by_dept[dept] = []
            users_by_dept[dept].append({
                "username": u.get('username'),
                "staff_id": u.get('staff_id'),
                "position": u.get('position', 'Staff')
            })
    except Exception as e:
        print(f"Error fetching users for transfer: {e}")

    if request.method == 'POST':
        receiver_username = request.form.get('receiver_username', '')
        remarks = request.form.get('remarks', '').strip()
        transfer_type = request.form.get('transfer_type', 'For action & forward').strip()
        expected_return_date = request.form.get('expected_return_date', '').strip()

        error = None
        if not receiver_username:
            error = "Please specify a destination staff member."

        if error is None:
            try:
                username = session.get('username')
                sender_rank = g.user.get('approval_rank', 1) if g.user else 1
                FileModel.initiate_transfer(
                    file_id, 
                    file_doc['current_location'], 
                    receiver_username, 
                    username, 
                    remarks, 
                    transfer_type, 
                    expected_return_date, 
                    sender_rank
                )
                flash(f"Transfer initiated! File {file_id} is now en route to '{receiver_username}'.", "success")
                return redirect(url_for('dashboard.view_dashboard'))
            except Exception as e:
                error = f"Transfer failed: {str(e)}"

        flash(error, "danger")

    return render_template('transfer_file.html', file=file_doc, users_by_dept=users_by_dept)

@file_bp.route('/transfers/<action>/<transfer_id>')
@login_required
@role_required(['Admin', 'Staff'])
def process_transfer(action, transfer_id):
    """
    Accepts or rejects an incoming custody transfer.
    Checks that the logged-in user belongs to the receiving department.
    """
    db = get_db()
    if db is None:
        flash("Database connection offline.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    try:
        transfer = db.transfers.find_one({"transfer_id": transfer_id})
        if not transfer:
            flash("Transfer record not found.", "danger")
            return redirect(url_for('dashboard.view_dashboard'))

        # Security check: only the exact targeted user can accept/reject custody
        username = session.get('username')
        role = session.get('user_role')

        if role != 'Admin' and transfer.get('receiver_username') != username:
            flash(f"Unauthorized: You cannot process a transfer specifically bound for '{transfer.get('receiver_username')}'.", "danger")
            return redirect(url_for('dashboard.view_dashboard'))

        if action == 'accept':
            FileModel.accept_transfer(transfer_id, username)
            flash(f"Custody of File {transfer['file_id']} has been accepted by you.", "success")
        elif action == 'reject':
            # Collect custom remarks if provided (for rejection we use a default log, or can capture custom notes)
            rejection_notes = request.args.get('notes', 'Receiver rejected custody transfer.')
            FileModel.reject_transfer(transfer_id, username, rejection_notes)
            flash(f"Custody transfer of File {transfer['file_id']} has been REJECTED. File remains in source department.", "warning")
        else:
            flash("Invalid transfer action requested.", "danger")
            
    except Exception as e:
        flash(f"Custody operation failed: {str(e)}", "danger")

    return redirect(url_for('dashboard.view_dashboard'))

@file_bp.route('/transfers/approve_hod/<transfer_id>', methods=['POST'])
@login_required
@role_required(['Admin', 'Staff'])
def approve_hod_transfer(transfer_id):
    """
    HOD signs off on a cross-department transfer initiated by a junior staff member.
    """
    user_rank = g.user.get('approval_rank', 1) if g.user else 1
    if user_rank < 3:
        flash("Unauthorized: Only Level 3 (HOD) and above can approve cross-department transfers.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))
        
    action = request.form.get('action', '')
    hod_remarks = request.form.get('hod_remarks', '').strip()
    username = session.get('username')
    
    try:
        if action == 'approve':
            FileModel.approve_hod_transfer(transfer_id, username, hod_remarks)
            flash(f"Cross-department transfer {transfer_id} approved.", "success")
        elif action == 'decline':
            FileModel.reject_transfer(transfer_id, username, f"HOD Declined: {hod_remarks}")
            flash(f"Transfer {transfer_id} declined by HOD.", "warning")
    except Exception as e:
        flash(f"HOD Approval operation failed: {str(e)}", "danger")
        
    return redirect(url_for('dashboard.view_approvals'))

@file_bp.route('/files/request/<file_id>', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Staff'])
def request_file(file_id):
    """
    Handles requesting a file from its current custodian.
    """
    file_doc = FileModel.find_by_file_id(file_id)
    if not file_doc:
        flash("File not found.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))
        
    user_dept = session.get('user_department')
    if file_doc['current_location'] == user_dept:
        flash("Your department already has custody of this file.", "info")
        return redirect(url_for('dashboard.view_dashboard'))
        
    if request.method == 'POST':
        reason = request.form.get('reason', '').strip()
        if not reason:
            flash("Please provide a reason for your request.", "danger")
        else:
            username = session.get('username')
            try:
                RequestModel.create_request(file_id, username, user_dept, file_doc['current_location'], reason)
                flash(f"Request for File {file_id} sent to {file_doc['current_location']}.", "success")
                return redirect(url_for('dashboard.view_requests'))
            except Exception as e:
                flash(f"Failed to submit request: {str(e)}", "danger")
                
    # Since we are using modals usually or a separate template for request, we can just redirect to dashboard or show a form.
    # We will assume a modal from history/track pages, which POSTs directly to this route.
    return redirect(url_for('dashboard.view_requests'))

@file_bp.route('/requests/respond/<request_id>', methods=['POST'])
@login_required
@role_required(['Admin', 'Staff'])
def respond_request(request_id):
    """
    Responds to an incoming file request.
    """
    action = request.form.get('action')
    response_notes = request.form.get('response_notes', '').strip()
    username = session.get('username')
    
    try:
        if action == 'approve':
            RequestModel.approve_request(request_id, username, response_notes)
            flash(f"Request {request_id} approved. You can now transfer the file.", "success")
        elif action == 'decline':
            RequestModel.decline_request(request_id, username, response_notes)
            flash(f"Request {request_id} declined.", "warning")
    except Exception as e:
        flash(f"Failed to process request: {str(e)}", "danger")
        
    return redirect(url_for('dashboard.view_requests'))

@file_bp.route('/files/track/<file_id>')
@login_required
def track_file(file_id):
    """
    Renders the visual, chronological audit timeline tracker for a file.
    """
    file_doc = FileModel.find_by_file_id(file_id)
    if not file_doc:
        flash(f"File '{file_id}' not found.", "danger")
        return redirect(url_for('dashboard.view_dashboard'))

    history = FileModel.get_file_history(file_id)
    return render_template('track_file.html', file=file_doc, history=history)

@file_bp.route('/files/search')
@login_required
def search_files():
    """
    Handles global and departmental file searching and advanced filtering.
    """
    query = request.args.get('q', '').strip()
    status_filter = request.args.get('status', '').strip()
    dept_filter = request.args.get('department', '').strip()

    db = get_db()
    departments = []
    if db is not None:
        try:
            departments = db.departments.distinct("name")
        except Exception:
            pass

    # Build search query
    mongo_query = {}
    if query:
        mongo_query["$or"] = [
            {"file_id": {"$regex": query, "$options": "i"}},
            {"file_number": {"$regex": query, "$options": "i"}},
            {"student_admission_number": {"$regex": query, "$options": "i"}},
            {"title": {"$regex": query, "$options": "i"}},
            {"description": {"$regex": query, "$options": "i"}}
        ]

    if status_filter:
        mongo_query["status"] = status_filter

    if dept_filter:
        mongo_query["current_location"] = dept_filter

    # If the user is a standard User or Staff member, restrict their transfer initiation to their own department.
    # The requirement says: "Show current file location", "Maintain complete movement history", "Search and filtering"
    # To facilitate real tracking across the institution, all users should be able to search files, but can only transfer files they currently hold.

    search_performed = bool(query or status_filter or dept_filter)
    files_list = []
    if db is not None and search_performed:
        try:
            files_list = list(db.files.find(mongo_query).sort("created_at", -1))
        except Exception as e:
            flash(f"Search failed: {str(e)}", "danger")

    return render_template(
        'history.html',
        files=files_list,
        query=query,
        status_filter=status_filter,
        dept_filter=dept_filter,
        departments=departments,
        search_performed=search_performed
    )

