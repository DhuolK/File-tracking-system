import uuid
from datetime import datetime, timezone
from bson import ObjectId
from pymongo import ReturnDocument
from database.db import get_db

class FileModel:
    """
    Model representing file metadata, transfer records, and audit history.
    Communicates directly with 'files' and 'transfers' collections in MongoDB.
    """

    @staticmethod
    def generate_unique_file_id():
        """
        Generates a structured, institutional File ID in the format: F-YYYY-XXXX
        where YYYY is the current year, and XXXX is a 4-digit sequential count.
        Uses MongoDB's find_one_and_update for transactional atomicity.
        """
        db = get_db()
        if db is None:
            # Fallback to random alphanumeric if DB is offline during generation
            return f"F-{datetime.now().year}-{uuid.uuid4().hex[:4].upper()}"

        current_year = datetime.now().year
        counter_id = f"file_serial_{current_year}"

        try:
            # Atomic increment
            counter = db.counters.find_one_and_update(
                {"_id": counter_id},
                {"$inc": {"seq": 1}},
                upsert=True,
                return_document=ReturnDocument.AFTER
            )
            seq = counter["seq"]
        except Exception:
            # Fallback if ReturnDocument or operation fails
            seq = 1

        return f"F-{current_year}-{seq:04d}"

    @staticmethod
    def generate_unique_file_number():
        """
        Generates a unique physical file number in the format: FT-YYYYMMDD-XXXX.
        This is used as the institution's auto-generated document control number.
        """
        db = get_db()
        if db is None:
            return f"FT-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"

        today = datetime.now().strftime('%Y%m%d')
        counter_id = f"file_number_{today}"

        try:
            counter = db.counters.find_one_and_update(
                {"_id": counter_id},
                {"$inc": {"seq": 1}},
                upsert=True,
                return_document=ReturnDocument.AFTER
            )
            seq = counter["seq"]
        except Exception:
            seq = 1

        return f"FT-{today}-{seq:04d}"

    @staticmethod
    def create_file(title, file_number, originating_department, description, created_by, student_admission_number=None, assigned_staff=None, attachment_filename=None, category="General Admin", format_type="Physical (with digital copy)", urgency="Low"):
        """
        Creates and registers a new file in the system.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database connection is not initialized.")

        file_id = FileModel.generate_unique_file_id()
        now = datetime.now(timezone.utc)

        file_document = {
            "file_id": file_id,
            "title": title.strip(),
            "category": category.strip(),
            "format_type": format_type.strip(),
            "urgency": urgency.strip(),
            "student_admission_number": student_admission_number.strip().upper() if student_admission_number else None,
            "file_number": file_number.strip().upper(),
            "originating_department": originating_department,
            "description": description.strip(),
            "assigned_staff": assigned_staff,
            "attachment_filename": attachment_filename,
            "status": "Active",  # Active, In Transit, Archived
            "created_by": created_by,  # Username/User ID
            "created_at": now,
            "current_location": originating_department
        }

        db.files.insert_one(file_document)

        # Log the initial registration in the history as a virtual transfer/milestone
        initial_history_log = {
            "transfer_id": f"REG-{uuid.uuid4().hex[:8].upper()}",
            "file_id": file_id,
            "sender_department": "System",
            "receiver_department": originating_department,
            "transferred_by": created_by,
            "transfer_date": now,
            "receive_date": now,
            "status": "Registered",
            "remarks": "Initial file registration and custody establishment."
        }
        db.transfers.insert_one(initial_history_log)

        return file_id

    @staticmethod
    def find_by_file_id(file_id):
        """
        Retrieves a file document by its custom file_id (e.g. F-2026-0001).
        """
        db = get_db()
        if db is None:
            return None
        return db.files.find_one({"file_id": file_id.strip()})

    @staticmethod
    def find_by_file_number(file_number):
        """
        Retrieves a file document by its institutional physical file number.
        """
        db = get_db()
        if db is None:
            return None
        return db.files.find_one({"file_number": file_number.strip().upper()})

    @staticmethod
    def initiate_transfer(file_id, sender_department, receiver_username, transferred_by, remarks, transfer_type, expected_return_date=None, sender_rank=1):
        """
        Initiates a department-to-department file transfer.
        Updates the file's status to 'In Transit' and inserts a pending transfer log.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")

        # Verify that file exists and is active in the sender's department
        file_doc = db.files.find_one({"file_id": file_id})
        if not file_doc:
            raise ValueError("File does not exist.")

        if file_doc["status"] == "In Transit":
            raise ValueError("File is already in transit and cannot be transferred.")

        if file_doc["current_location"] != sender_department:
            raise ValueError(f"Unauthorized: This file is currently at '{file_doc['current_location']}', not '{sender_department}'.")

        # Look up the receiver user to find their department
        receiver_user = db.users.find_one({"username": receiver_username})
        if not receiver_user:
            raise ValueError(f"Destination user '{receiver_username}' not found.")
            
        receiver_department = receiver_user.get("department", "Unknown")
        receiver_staff_id = receiver_user.get("staff_id", "")

        if sender_department == receiver_department:
            raise ValueError(f"Sender and receiver departments must be different. User {receiver_username} is also in {sender_department}.")

        now = datetime.now(timezone.utc)
        transfer_id = f"TX-{uuid.uuid4().hex[:8].upper()}"

        is_cross_dept = sender_department != receiver_department
        requires_hod_approval = True if (is_cross_dept and int(sender_rank) < 3) else False

        # 1. Create the transfer record
        transfer_doc = {
            "transfer_id": transfer_id,
            "file_id": file_id,
            "sender_department": sender_department,
            "receiver_department": receiver_department,
            "receiver_username": receiver_username,
            "receiver_staff_id": receiver_staff_id,
            "transferred_by": transferred_by,
            "transfer_type": transfer_type.strip(),
            "expected_return_date": expected_return_date.strip() if expected_return_date else None,
            "is_cross_dept": is_cross_dept,
            "requires_hod_approval": requires_hod_approval,
            "hod_approved": False if requires_hod_approval else True,
            "transfer_date": now,
            "receive_date": None,
            "status": "Pending HOD Approval" if requires_hod_approval else "Pending Acceptance",
            "remarks": remarks.strip()
        }
        db.transfers.insert_one(transfer_doc)

        # 2. Update file status to 'In Transit'
        db.files.update_one(
            {"file_id": file_id},
            {"$set": {"status": "In Transit"}}
        )

        return transfer_id

    @staticmethod
    def accept_transfer(transfer_id, received_by):
        """
        Accepts a pending transfer.
        Updates file status to 'Active', changes its current location, and marks the transfer completed.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")

        transfer = db.transfers.find_one({"transfer_id": transfer_id, "status": "Pending Acceptance"})
        if not transfer:
            raise ValueError("Pending transfer record not found or already processed.")

        now = datetime.now(timezone.utc)

        # 1. Update transfer log
        db.transfers.update_one(
            {"transfer_id": transfer_id},
            {
                "$set": {
                    "status": "Accepted",
                    "receive_date": now,
                    "received_by": received_by
                }
            }
        )

        # 2. Update file location and status
        db.files.update_one(
            {"file_id": transfer["file_id"]},
            {
                "$set": {
                    "status": "Active",
                    "current_location": transfer["receiver_department"]
                }
            }
        )

        return transfer["file_id"]

    @staticmethod
    def reject_transfer(transfer_id, rejected_by, rejection_remarks=""):
        """
        Rejects a pending transfer.
        Returns the file to 'Active' status under the sender department and logs rejection.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")

        transfer = db.transfers.find_one({"transfer_id": transfer_id, "status": "Pending Acceptance"})
        if not transfer:
            raise ValueError("Pending transfer record not found or already processed.")

        now = datetime.now(timezone.utc)
        remarks = f"REJECTED: {rejection_remarks}".strip()

        # 1. Update transfer log
        db.transfers.update_one(
            {"transfer_id": transfer_id},
            {
                "$set": {
                    "status": "Rejected",
                    "receive_date": now,
                    "received_by": rejected_by,
                    "remarks": remarks
                }
            }
        )

        # 2. Revert file status back to 'Active' under its previous sender department location
        db.files.update_one(
            {"file_id": transfer["file_id"]},
            {
                "$set": {
                    "status": "Active"
                }
            }
        )

        return transfer["file_id"]

    @staticmethod
    def get_file_history(file_id):
        """
        Retrieves the complete tracking log/history for a file, sorted by transfer date ascending.
        """
        db = get_db()
        if db is None:
            return []
        return list(db.transfers.find({"file_id": file_id}).sort("transfer_date", 1))

    @staticmethod
    def search_files(search_query, department=None):
        """
        Searches files by file_id, file_number, or title.
        Optionally filters results to show only files currently in a specific department.
        """
        db = get_db()
        if db is None:
            return []

        query = {}
        search_query = search_query.strip()
        
        if search_query:
            query["$or"] = [
                {"file_id": {"$regex": search_query, "$options": "i"}},
                {"file_number": {"$regex": search_query, "$options": "i"}},
                {"student_admission_number": {"$regex": search_query, "$options": "i"}},
                {"title": {"$regex": search_query, "$options": "i"}}
            ]

        if department:
            query["current_location"] = department

        return list(db.files.find(query).sort("created_at", -1))
        
    @staticmethod
    def approve_hod_transfer(transfer_id, hod_username, hod_remarks=""):
        """
        HOD approves a cross-dept transfer. 
        Updates status to 'Pending Acceptance' and adds the HOD endorsement remark.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")

        transfer = db.transfers.find_one({"transfer_id": transfer_id, "status": "Pending HOD Approval"})
        if not transfer:
            raise ValueError("Transfer record not found or not waiting for HOD approval.")

        # Update the transfer to allow the recipient to accept it
        db.transfers.update_one(
            {"transfer_id": transfer_id},
            {
                "$set": {
                    "status": "Pending Acceptance",
                    "hod_approved": True,
                    "remarks": (transfer.get("remarks", "") + f" | HOD Endorsement ({hod_username}): {hod_remarks}").strip()
                }
            }
        )
        return transfer["file_id"]

    @staticmethod
    def get_analytics_summary(department=None, created_by=None, **kwargs):
        """
        Generates comprehensive statistics and overview details.
        """
        db = get_db()
        if db is None:
            return {"total": 0, "active": 0, "in_transit": 0, "incoming_pending": 0, "outgoing_pending": 0}

        query = {}
        if department:
            query["current_location"] = department
        if created_by:
            query["created_by"] = created_by

        total = db.files.count_documents(query)
        active = db.files.count_documents({**query, "status": "Active"})
        in_transit = db.files.count_documents({**query, "status": "In Transit"})

        # Pending incoming transfers (sent by another department to this department)
        incoming_pending = 0
        outgoing_pending = 0
        if department:
            incoming_pending = db.transfers.count_documents({
                "receiver_department": department,
                "status": "Pending Acceptance"
            })
            outgoing_pending = db.transfers.count_documents({
                "sender_department": department,
                "status": "Pending Acceptance"
            })
        elif created_by:
            # Personal user view has no departmental transfer counts.
            incoming_pending = 0
            outgoing_pending = 0

        return {
            "total": total,
            "active": active,
            "in_transit": in_transit,
            "incoming_pending": incoming_pending,
            "outgoing_pending": outgoing_pending
        }
