CLOUD-BASED AUTOMATED IMAGE MODERATION PIPELINE

Folder structure
cloud_image_moderation_pipeline/
  frontend/
    index.html       (HTML, CSS and JavaScript; CSS is internal)
  backend/
    app.py           (single-file Python Flask backend)
  requirements.txt
  README.txt

FEATURES
- User registration and login
- Password hashing and session-based authentication
- Image upload with file type and size validation
- Google Cloud Vision SafeSearch moderation integration
- Returns APPROVED or REVIEW_REQUIRED based on configured SafeSearch results
- Uploaded image is deleted after processing; only the moderation result is returned

RUN LOCALLY (Windows)
1. Install Python 3.10+.
2. Open Command Prompt in this project folder.
3. Create and activate a virtual environment (recommended):
   python -m venv venv
   venv\Scripts\activate
4. Install dependencies:
   pip install -r requirements.txt
5. Configure Google Cloud Vision:
   - Create/select a Google Cloud project and enable the Cloud Vision API.
   - Create a service account with permission to use the Vision API and download its JSON key.
   - Set the environment variable to the full key-file path:
     set GOOGLE_APPLICATION_CREDENTIALS=C:\path\to\service-account-key.json
   - Set a strong Flask secret:
     set FLASK_SECRET_KEY=replace-with-a-long-random-secret
6. Start the app:
   python backend\app.py
7. Open http://127.0.0.1:5000 in your browser.

IMPORTANT
- Without Google Cloud credentials, registration/login and upload validation work, but cloud moderation reports NOT_CONFIGURED.
- Never upload service-account JSON keys to GitHub or place them in the frontend.
- This is an academic starter, not production-ready. Before public deployment use HTTPS,
  secure cookie settings, CSRF protection, rate limiting, database migrations, malware
  scanning, access controls, and managed secret storage.
- The demo database (users.db) is created in the project root when the backend starts.
- The uploads directory is created automatically and temporary uploaded images are removed
  after processing.
