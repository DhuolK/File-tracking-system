import uuid
from datetime import datetime, timezone
from database.db import get_db

class RequestModel:
    """
    Model for handling file requests between staff.
    """

    @staticmethod
    def create_request(file_id, requester_username, requester_department, custodian_department, reason):
        db = get_db()
        if db is None:
            raise ConnectionError("Database connection is not initialized.")
            
        now = datetime.now(timezone.utc)
        request_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"
        
        request_doc = {
            "request_id": request_id,
            "file_id": file_id,
            "requester_username": requester_username,
            "requester_department": requester_department,
            "custodian_department": custodian_department,
            "reason": reason,
            "status": "Pending", # Pending, Approved, Declined
            "created_at": now,
            "response_date": None,
            "response_notes": ""
        }
        
        db.requests.insert_one(request_doc)
        return request_id

    @staticmethod
    def get_pending_requests_for_department(department):
        db = get_db()
        if db is None:
            return []
        return list(db.requests.find({"custodian_department": department, "status": "Pending"}).sort("created_at", -1))
        
    @staticmethod
    def get_user_outgoing_requests(username):
        db = get_db()
        if db is None:
            return []
        return list(db.requests.find({"requester_username": username}).sort("created_at", -1))

    @staticmethod
    def approve_request(request_id, responder_username, response_notes=""):
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")
            
        now = datetime.now(timezone.utc)
        db.requests.update_one(
            {"request_id": request_id},
            {
                "$set": {
                    "status": "Approved",
                    "response_date": now,
                    "response_notes": f"Approved by {responder_username}: {response_notes}"
                }
            }
        )
        return True
        
    @staticmethod
    def decline_request(request_id, responder_username, response_notes=""):
        db = get_db()
        if db is None:
            raise ConnectionError("Database offline.")
            
        now = datetime.now(timezone.utc)
        db.requests.update_one(
            {"request_id": request_id},
            {
                "$set": {
                    "status": "Declined",
                    "response_date": now,
                    "response_notes": f"Declined by {responder_username}: {response_notes}"
                }
            }
        )
        return True
