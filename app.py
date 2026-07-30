import os
from flask import Flask, redirect, url_for, session
from config import Config
from database.db import init_db
from routes.auth_routes import auth_bp
from routes.file_routes import file_bp
from routes.dashboard_routes import dashboard_bp

def create_app():
    """
    Application factory to configure and initialize the Flask web application.
    """
    app = Flask(__name__)
    app.config.from_object(Config)

    # Initialize PyMongo Client and seed initial academic structure
    init_db(app)

    # Register modular routes (Blueprints)
    app.register_blueprint(auth_bp)
    app.register_blueprint(file_bp)
    app.register_blueprint(dashboard_bp)

    # Root route redirecting directly to the operations dashboard
    @app.route('/')
    def index():
        if session.get('user_id'):
            return redirect(url_for('dashboard.view_dashboard'))
        return redirect(url_for('auth.login'))

    # Custom global context processor to make sure 'session' variables are easy to trace
    @app.context_processor
    def inject_system_variables():
        return {
            'system_name': 'Institutional File Tracking System',
            'current_year': 2026
        }

    # Register custom error handlers for robust production error trapping
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template_error("Page Not Found", "The requested operational resource could not be located.", 404)

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template_error("Internal System Error", "The tracking system encountered an unexpected server-side exception.", 500)

    @app.errorhandler(403)
    def forbidden(e):
        return render_template_error("Access Forbidden", "You do not possess the required security clearance for this folder module.", 403)

    def render_template_error(title, message, code):
        from flask import render_template_string
        error_template = """
        {% extends 'base.html' %}
        {% block title %}{{ code }} - Error{% endblock %}
        {% block content %}
        <div style="max-width: 600px; margin: 50px auto; text-align: center;">
            <div class="glass-card" style="padding: 40px; border-top: 4px solid var(--danger);">
                <h1 style="font-size: 5rem; font-family: 'Outfit'; color: var(--danger); margin-bottom: 10px;">{{ code }}</h1>
                <h2 style="font-size: 1.5rem; margin-bottom: 15px; color: var(--text-main);">{{ title }}</h2>
                <p style="color: var(--text-muted); margin-bottom: 25px;">{{ message }}</p>
                <a href="{{ url_for('dashboard.view_dashboard') }}" class="btn btn-primary">Return to Dashboard</a>
            </div>
        </div>
        {% endblock %}
        """
        return render_template_string(error_template, title=title, message=message, code=code), code

    return app

# Development server execution
if __name__ == '__main__':
    app = create_app()
    
    # Read host and port from environment or set standard defaults
    host = os.getenv("FLASK_RUN_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_RUN_PORT", 5000))
    
    app.run(host=host, port=port, debug=app.config.get("DEBUG", True))
