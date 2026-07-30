import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    """Base configuration settings for the File Tracking System."""
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "fallback_secure_key_9823476293")
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/file_tracking")
    ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = ENV == "development"
    UPLOAD_FOLDER = os.path.join(basedir, 'static', 'uploads')
    """Base configuration settings for the File Tracking System."""
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "fallback_secure_key_9823476293")
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/file_tracking")
    ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = ENV == "development"

    # Pre-configured list of Schools and their respective Departments for seeding
    DEPARTMENTS_MAPPING = {
        "School of Science, Engineering & Technology": [
            "Department of Computer Science & Information Technology",
            "Department of Mathematics and Actuarial Science",
            "Department of Physical and Biological Sciences"
        ],
        "School of Medicine & Health Sciences": [
            "Department of Family Medicine",
            "Department of Nursing",
            "Department of Clinical Medicine",
            "Department of Human Nutrition & Dietetics",
            "Department of Medical Laboratory Sciences",
            "Department of Public Health"
        ],
        "School of Business & Economics": [
            "Department of Business Administration",
            "Department of Accounting and Finance",
            "Department of Management Science"
        ],
        "School of Education, Humanities & Social Sciences": [
            "Department of Educational Foundations",
            "Department of Humanities and Social Sciences"
        ],
        "School of Law": [
            "Department of Public Law",
            "Department of Private Law"
        ],
        "School of Music & Media": [
            "Department of Music",
            "Department of Media and Communication Studies"
        ],
        "School of Pharmacy": [
            "Department of Pharmacology and Pharmacognosy",
            "Department of Pharmaceutics and Pharmacy Practice"
        ],
        "Institute of Postgraduate Studies": [
            "Department of Postgraduate Research and Coordination"
        ]
    }
