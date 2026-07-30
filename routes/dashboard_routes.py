from flask import Blueprint, render_template, session, redirect, url_for, g
from routes.auth_routes import login_required, role_required
from models.file_model import FileModel
from models.request_model import RequestModel
from database.db import get_db

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/dashboard')
@login_required
def view_dashboard():
    """
    Renders the central system dashboard.
    Tailors statistics, metrics, and actionable transfer tables based on user role:
      - Admin:  Institutional overview — all pending transfers, all recent files, density chart.
      - Staff:  Department-scoped operational view — incoming/outgoing transfers, HOD approvals,
                file requests, custody files, and departmental density.
      - User:   Personal view — only files they registered and their own activity log.
                No transfers, requests, or approvals are shown.
    """
    db = get_db()
    if db is None:
        return render_template('dashboard.html', error="Database connection offline.")

    role = session.get('user_role')
    user_dept = session.get('user_department')
    username = session.get('username')

    # ── Shared defaults ──
    incoming_pending = []
    outgoing_pending = []
    recent_custody_files = []
    recent_activities = []
    dept_densities = []
    pending_hod_approvals = []
    incoming_requests = []

    # 1. Determine scope for stat counts
    if role == 'Admin':
        stats = FileModel.get_analytics_summary()
    elif role == 'Staff':
        stats = FileModel.get_analytics_summary(department=user_dept)
    else:
        stats = FileModel.get_analytics_summary(None, username)

    # 2. Role-specific queries
    staff_activities = []
    student_activities = []
    try:
        if role == 'Admin':
            # ── ADMIN: system-wide oversight ──
            incoming_pending = list(db.transfers.find({"status": "Pending Acceptance"}).sort("transfer_date", -1))
            recent_custody_files = list(db.files.find({}).sort("created_at", -1).limit(10))

            # Separate student and staff actions for admin audit view
            user_docs = list(db.users.find({"role": {"$in": ["User", "Staff", "Admin"]}}, {"username": 1, "role": 1, "_id": 0}))
            student_usernames = [u['username'] for u in user_docs if u.get('role') == 'User']
            staff_usernames = [u['username'] for u in user_docs if u.get('role') in ['Staff', 'Admin']]

            student_activities = list(db.transfers.find({"transferred_by": {"$in": student_usernames}}).sort("transfer_date", -1).limit(5)) if student_usernames else []
            staff_activities = list(db.transfers.find({"transferred_by": {"$in": staff_usernames}}).sort("transfer_date", -1).limit(5)) if staff_usernames else []
            recent_activities = list(db.transfers.find({}).sort("transfer_date", -1).limit(5))

        elif role == 'Staff':
            # ── STAFF: department-scoped operational view ──
            incoming_pending = list(db.transfers.find({
                "receiver_username": username,
                "status": "Pending Acceptance"
            }).sort("transfer_date", -1))

            outgoing_pending = list(db.transfers.find({
                "sender_department": user_dept,
                "status": "Pending Acceptance"
            }).sort("transfer_date", -1))

            recent_custody_files = list(db.files.find({
                "current_location": user_dept,
                "status": "Active"
            }).sort("created_at", -1).limit(10))

            recent_activities = list(db.transfers.find({
                "$or": [
                    {"sender_department": user_dept},
                    {"receiver_department": user_dept}
                ]
            }).sort("transfer_date", -1).limit(5))

            # HOD approvals (only for approval rank >= 3)
            user_rank = g.user.get('approval_rank', 1) if g.user else 1
            if int(user_rank) >= 3:
                pending_hod_approvals = list(db.transfers.find({
                    "sender_department": user_dept,
                    "status": "Pending HOD Approval"
                }).sort("transfer_date", -1))

            # Incoming file requests for the department
            incoming_requests = list(db.requests.find({
                "custodian_department": user_dept,
                "status": "Pending"
            }).sort("created_at", -1)) if hasattr(db, 'requests') else []

        else:
            # ── USER: personal-only view ──
            incoming_pending = []
            outgoing_pending = []

            recent_custody_files = list(db.files.find({
                "created_by": username
            }).sort("created_at", -1).limit(10))

            # Show only this user's personal activity
            student_activities = list(db.transfers.find({
                "$or": [
                    {"transferred_by": username},
                    {"received_by": username},
                    {"file_id": {"$in": [f["file_id"] for f in list(db.files.find({"created_by": username}, {"file_id": 1}))]}}
                ]
            }).sort("transfer_date", -1).limit(5))
            recent_activities = student_activities

        # Department density chart (Admin only)
        if role == 'Admin':
            pipeline = [
                {"$group": {"_id": "$current_location", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
                {"$limit": 5}
            ]
            dept_densities = list(db.files.aggregate(pipeline))

    except Exception as e:
        print(f"Error loading dashboard tables: {e}")

    return render_template(
        'dashboard.html',
        stats=stats,
        incoming_pending=incoming_pending,
        outgoing_pending=outgoing_pending,
        recent_custody_files=recent_custody_files,
        recent_activities=recent_activities,
        dept_densities=dept_densities,
        pending_hod_approvals=pending_hod_approvals,
        incoming_requests=incoming_requests
    )


# ─────────────────────────────────────────────────────────────
#  TRANSFERS PAGE
# ─────────────────────────────────────────────────────────────
@dashboard_bp.route('/transfers')
@login_required
@role_required(['Admin', 'Staff'])
def view_transfers():
    """
    Dedicated page listing all incoming, outgoing, and completed transfers.
    """
    db = get_db()
    if db is None:
        return render_template('transfers.html', error="Database connection offline.")

    role = session.get('user_role')
    user_dept = session.get('user_department')
    username = session.get('username')

    try:
        if role == 'Admin':
            incoming_pending = list(db.transfers.find({"status": "Pending Acceptance"}).sort("transfer_date", -1))
            outgoing_pending = []
            completed_transfers = list(db.transfers.find({
                "status": {"$in": ["Accepted", "Rejected"]}
            }).sort("transfer_date", -1).limit(25))
        else:
            incoming_pending = list(db.transfers.find({
                "receiver_username": username,
                "status": "Pending Acceptance"
            }).sort("transfer_date", -1))

            outgoing_pending = list(db.transfers.find({
                "sender_department": user_dept,
                "status": "Pending Acceptance"
            }).sort("transfer_date", -1))

            completed_transfers = list(db.transfers.find({
                "$or": [
                    {"sender_department": user_dept},
                    {"receiver_department": user_dept}
                ],
                "status": {"$in": ["Accepted", "Rejected"]}
            }).sort("transfer_date", -1).limit(25))

    except Exception as e:
        print(f"Error loading transfers page: {e}")
        incoming_pending = []
        outgoing_pending = []
        completed_transfers = []

    return render_template(
        'transfers.html',
        incoming_pending=incoming_pending,
        outgoing_pending=outgoing_pending,
        completed_transfers=completed_transfers
    )


# ─────────────────────────────────────────────────────────────
#  FILE REQUESTS PAGE
# ─────────────────────────────────────────────────────────────
@dashboard_bp.route('/requests')
@login_required
@role_required(['Admin', 'Staff'])
def view_requests():
    """
    Dedicated page for managing inbound and outbound file requests.
    """
    role = session.get('user_role')
    user_dept = session.get('user_department')
    username = session.get('username')

    try:
        if role == 'Admin':
            db = get_db()
            incoming_requests = list(db.requests.find({"status": "Pending"}).sort("created_at", -1)) if db else []
            outgoing_requests = []
            resolved_requests = list(db.requests.find({
                "status": {"$in": ["Approved", "Declined"]}
            }).sort("created_at", -1).limit(25)) if db else []
        else:
            incoming_requests = RequestModel.get_pending_requests_for_department(user_dept)
            outgoing_requests = RequestModel.get_user_outgoing_requests(username)
            db = get_db()
            resolved_requests = list(db.requests.find({
                "custodian_department": user_dept,
                "status": {"$in": ["Approved", "Declined"]}
            }).sort("created_at", -1).limit(25)) if db else []
    except Exception as e:
        print(f"Error loading requests page: {e}")
        incoming_requests = []
        outgoing_requests = []
        resolved_requests = []

    return render_template(
        'file_requests.html',
        incoming_requests=incoming_requests,
        outgoing_requests=outgoing_requests,
        resolved_requests=resolved_requests
    )


# ─────────────────────────────────────────────────────────────
#  APPROVALS PAGE
# ─────────────────────────────────────────────────────────────
@dashboard_bp.route('/approvals')
@login_required
@role_required(['Admin', 'Staff'])
def view_approvals():
    """
    Dedicated page for HOD-level approval workflows.
    Shows pending and resolved cross-department approvals.
    """
    db = get_db()
    if db is None:
        return render_template('approvals.html', error="Database connection offline.")

    role = session.get('user_role')
    user_dept = session.get('user_department')
    user_rank = g.user.get('approval_rank', 1) if g.user else 1

    try:
        if role == 'Admin':
            # Admin sees all HOD pending items system-wide
            pending_hod_approvals = list(db.transfers.find({
                "status": "Pending HOD Approval"
            }).sort("transfer_date", -1))

            resolved_approvals = list(db.transfers.find({
                "status": {"$in": ["Accepted", "Rejected"]},
                "transfer_type": {"$exists": True}
            }).sort("transfer_date", -1).limit(25))

        elif int(user_rank) >= 3:
            # HOD and above see items requiring their sign-off
            pending_hod_approvals = list(db.transfers.find({
                "sender_department": user_dept,
                "status": "Pending HOD Approval"
            }).sort("transfer_date", -1))

            resolved_approvals = list(db.transfers.find({
                "sender_department": user_dept,
                "status": {"$in": ["Accepted", "Rejected", "Pending Acceptance"]},
                "transfer_type": {"$exists": True}
            }).sort("transfer_date", -1).limit(25))
        else:
            pending_hod_approvals = []
            resolved_approvals = []

    except Exception as e:
        print(f"Error loading approvals page: {e}")
        pending_hod_approvals = []
        resolved_approvals = []

    return render_template(
        'approvals.html',
        pending_hod_approvals=pending_hod_approvals,
        resolved_approvals=resolved_approvals,
        user_rank=int(user_rank)
    )


# ─────────────────────────────────────────────────────────────
#  IDENTITY PROFILE PAGE
# ─────────────────────────────────────────────────────────────
@dashboard_bp.route('/profile')
@login_required
def view_profile():
    """
    Dedicated Identity Profile page showing staff details,
    recent activity, and account information.
    """
    db = get_db()

    # Gather user's file activity stats
    username = session.get('username')
    user_dept = session.get('user_department')

    try:
        files_registered = db.files.count_documents({"created_by": username}) if db else 0
        transfers_initiated = db.transfers.count_documents({"transferred_by": username}) if db else 0
        transfers_received = db.transfers.count_documents({
            "received_by": username, "status": "Accepted"
        }) if db else 0
        pending_actions = db.transfers.count_documents({
            "receiver_department": user_dept,
            "status": "Pending Acceptance"
        }) if db else 0

        # Recent personal activity
        recent_activity = list(db.transfers.find({
            "$or": [
                {"transferred_by": username},
                {"received_by": username}
            ]
        }).sort("transfer_date", -1).limit(10)) if db else []

    except Exception as e:
        print(f"Error loading profile data: {e}")
        files_registered = 0
        transfers_initiated = 0
        transfers_received = 0
        pending_actions = 0
        recent_activity = []

    return render_template(
        'profile.html',
        files_registered=files_registered,
        transfers_initiated=transfers_initiated,
        transfers_received=transfers_received,
        pending_actions=pending_actions,
        recent_activity=recent_activity
    )
