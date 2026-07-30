import logging
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from config import Config

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global database variables
mongo_client = None
db = None

def init_db(app=None):
    """
    Initializes the MongoDB connection using the configured URI.
    Can be called with a Flask app instance to store the client on app.config.
    """
    global mongo_client, db
    
    mongo_uri = Config.MONGO_URI if app is None else app.config.get("MONGO_URI", Config.MONGO_URI)
    
    try:
        # Connect to MongoDB client with a short timeout to fail fast if server is offline
        mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
        
        # Force a connection check
        mongo_client.admin.command('ping')
        
        # Get the default database from the URI, or default to 'file_tracking'
        db_name = mongo_uri.split('/')[-1].split('?')[0]
        if not db_name:
            db_name = "file_tracking"
            
        db = mongo_client[db_name]
        logger.info(f"Successfully connected to MongoDB database: '{db_name}'")
        
        # Seed default departments and schools
        seed_database()
        
        return db
        
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        logger.error(f"Failed to connect to MongoDB at {mongo_uri}: {e}")
        db = None
        return None

def get_db():
    """
    Returns the database database instance.
    If not initialized, initializes using the default Config.
    """
    global db
    if db is None:
        init_db()
    return db

def seed_database():
    """
    Seeds the database with schools and departments if they do not exist.
    Also ensures database indexes exist for performance and uniqueness constraints.
    """
    global db
    if db is None:
        return
        
    # 1. Create indexes
    try:
        # Users indexes
        db.users.create_index("email", unique=True)
        db.users.create_index("username", unique=True)
        
        # Files indexes
        db.files.create_index("file_id", unique=True)
        db.files.create_index("file_number", unique=True)
        db.files.create_index("status")
        db.files.create_index("current_location")
        
        # Transfers indexes
        db.transfers.create_index("transfer_id", unique=True)
        db.transfers.create_index("file_id")
        db.transfers.create_index("status")
        
        # Departments indexes
        db.departments.create_index([("school", 1), ("name", 1)], unique=True)
        
        logger.info("Successfully configured MongoDB indexes.")
    except Exception as e:
        logger.warning(f"Error creating indexes: {e}")
        
    # 2. Seed departments
    try:
        dept_count = db.departments.count_documents({})
        if dept_count == 0:
            logger.info("No departments found. Seeding default department hierarchy...")
            seed_data = []
            for school, departments in Config.DEPARTMENTS_MAPPING.items():
                for dept_name in departments:
                    seed_data.append({
                        "name": dept_name,
                        "school": school
                    })
            if seed_data:
                db.departments.insert_many(seed_data)
                logger.info(f"Seeded {len(seed_data)} departments successfully.")
        else:
            logger.info(f"Database already contains {dept_count} departments. Seeding skipped.")
    except Exception as e:
        logger.error(f"Error seeding database: {e}")
