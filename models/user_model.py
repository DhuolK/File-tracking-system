import bcrypt
from datetime import datetime
from bson import ObjectId
from database.db import get_db

class UserModel:
    """
    Model representing user data and containing authentication/authorization utilities.
    Communicates directly with the 'users' collection in MongoDB.
    """
    
    @staticmethod
    def create_user(username, email, password, role, department, staff_id=None, school=None, position=None, approval_rank=1, phone_number=None):
        """
        Hashes password and inserts a new user record in MongoDB.
        Returns the inserted user's ID on success, or None on failure.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database connection is not initialized.")
            
        # Hash password using bcrypt
        salt = bcrypt.gensalt()
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), salt)
        
        user_document = {
            "username": username.strip(),
            "email": email.strip().lower(),
            "hashed_password": hashed_password, # Stored as binary bytes in MongoDB
            "role": role,
            "department": department,
            "staff_id": staff_id.strip() if staff_id else "",
            "school": school.strip() if school else "",
            "position": position.strip() if position else "",
            "approval_rank": int(approval_rank),
            "phone_number": phone_number.strip() if phone_number else "",
            "status": "Active",
            "created_at": datetime.utcnow()
        }

        result = db.users.insert_one(user_document)
        return result.inserted_id

    @staticmethod
    def verify_password(stored_password, provided_password):
        """
        Verifies if the provided password matches the stored bcrypt hash.
        Supports both bytes and string input formats for stored_password.
        """
        if isinstance(stored_password, str):
            stored_password = stored_password.encode('utf-8')
        return bcrypt.checkpw(provided_password.encode('utf-8'), stored_password)

    @staticmethod
    def find_by_email(email):
        """
        Finds a user document by their email.
        """
        db = get_db()
        if db is None:
            return None
        return db.users.find_one({"email": email.strip().lower()})

    @staticmethod
    def find_by_username(username):
        """
        Finds a user document by their username.
        """
        db = get_db()
        if db is None:
            return None
        return db.users.find_one({"username": username.strip()})

    @staticmethod
    def find_by_id(user_id):
        """
        Finds a user document by their ObjectId (as string or ObjectId).
        """
        db = get_db()
        if db is None:
            return None
            
        if isinstance(user_id, str):
            try:
                user_id = ObjectId(user_id)
            except Exception:
                return None
                
        return db.users.find_one({"_id": user_id})
        
    @staticmethod
    def get_all_users():
        """
        Returns all registered users in the database (without passwords).
        """
        db = get_db()
        if db is None:
            return []
        return list(db.users.find({}, {"hashed_password": 0}))

    @staticmethod
    def update_status(user_id, new_status):
        """
        Updates the status of a user account.
        """
        db = get_db()
        if db is None:
            raise ConnectionError("Database connection is not initialized.")

        if isinstance(user_id, str):
            try:
                user_id = ObjectId(user_id)
            except Exception:
                raise ValueError("Invalid user ID.")

        result = db.users.update_one({"_id": user_id}, {"$set": {"status": new_status}})
        return result.modified_count

    @staticmethod
    def delete_user_by_id(user_id):
        """
        Marks a user account as deleted.
        """
        return UserModel.update_status(user_id, "Deleted")

    @staticmethod
    def get_user_activity_summary(username):
        """
        Returns counts and recent activity entries for a given user.
        """
        db = get_db()
        if db is None:
            return {
                "files_registered": 0,
                "transfers_initiated": 0,
                "transfers_received": 0,
                "recent_files": [],
                "recent_transfers": []
            }

        files_registered = db.files.count_documents({"created_by": username})
        transfers_initiated = db.transfers.count_documents({"transferred_by": username})
        transfers_received = db.transfers.count_documents({"received_by": username})

        recent_files = list(db.files.find({"created_by": username}).sort("created_at", -1).limit(10))
        recent_transfers = list(db.transfers.find({
            "$or": [
                {"transferred_by": username},
                {"received_by": username}
            ]
        }).sort("transfer_date", -1).limit(10))

        return {
            "files_registered": files_registered,
            "transfers_initiated": transfers_initiated,
            "transfers_received": transfers_received,
            "recent_files": recent_files,
            "recent_transfers": recent_transfers
        }
