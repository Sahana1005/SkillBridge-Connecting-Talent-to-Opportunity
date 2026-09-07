from flask import Flask, render_template, request, redirect, session, flash
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from werkzeug.utils import secure_filename
import os
import PyPDF2
import docx

app = Flask(__name__)
app.secret_key = "skillbridge_secret"

# ---------------- DATABASE CONFIG ----------------
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'Planet$universe'
app.config['MYSQL_DB'] = 'skillbridge'

mysql = MySQL(app)

# ---------------- FILE UPLOAD CONFIG ----------------
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ---------------- TECH SKILLS ----------------
TECH_SKILLS = [
    "python", "java", "c++", "sql", "html", "css",
    "javascript", "machine learning", "data analysis",
    "flask", "django", "mysql", "react", "aws"
]

# ---------------- HELPER FUNCTIONS ----------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_pdf(filepath):
    text = ""
    with open(filepath, 'rb') as file:
        reader = PyPDF2.PdfReader(file)
        for page in reader.pages:
            if page.extract_text():
                text += page.extract_text()
    return text

def extract_text_from_docx(filepath):
    doc = docx.Document(filepath)
    return "\n".join([para.text for para in doc.paragraphs])

# ---------------- CAREER ROADMAP GENERATOR ----------------
def generate_career_roadmap(missing_skills):
    roadmap = []
    step_num = 1
    for skill in missing_skills:
        roadmap.append(f"Step {step_num}: Learn {skill} via online courses or tutorials")
        step_num += 1
        roadmap.append(f"Step {step_num}: Apply {skill} in a small project")
        step_num += 1
        roadmap.append(f"Step {step_num}: Practice {skill} in mock exercises or challenges")
        step_num += 1
    if not roadmap:
        roadmap.append("You already match all required skills! Focus on projects, certifications, and soft skills.")
    return roadmap

# ---------------- ROUTES ----------------
@app.route('/')
def home():
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            flash("Email already registered!", "danger")
            return redirect('/register')
        cur.execute("INSERT INTO users(name,email,password) VALUES(%s,%s,%s)", (name, email, password))
        mysql.connection.commit()
        cur.close()
        flash("Registration Successful! Please Login.", "success")
        return redirect('/')
    return render_template('register.html')

@app.route('/login', methods=['POST'])
def login():
    email = request.form['email']
    password = request.form['password']
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM users WHERE email=%s", (email,))
    user = cur.fetchone()
    cur.close()
    if user and check_password_hash(user[3], password):
        session['user'] = user[1]
        flash("Login Successful!", "success")
        return redirect('/dashboard')
    flash("Invalid Credentials!", "danger")
    return redirect('/')

@app.route('/dashboard')
def dashboard():
    if 'user' in session:
        return render_template('dashboard.html', name=session['user'])
    return redirect('/')

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if 'user' not in session:
        return redirect('/')
    if request.method == 'POST':
        if 'resume' not in request.files:
            flash("No file selected!", "danger")
            return redirect('/upload')
        file = request.files['resume']
        if file.filename == '':
            flash("No file selected!", "danger")
            return redirect('/upload')
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            # Extract text
            if filename.endswith('.pdf'):
                resume_text = extract_text_from_pdf(filepath)
            elif filename.endswith('.docx'):
                resume_text = extract_text_from_docx(filepath)
            # Extract skills
            resume_text_lower = resume_text.lower()
            extracted_skills = [skill.lower() for skill in TECH_SKILLS if skill.lower() in resume_text_lower]
            # Fetch jobs
            cur = mysql.connection.cursor()
            cur.execute("SELECT title, description, required_skills FROM jobs")
            jobs = cur.fetchall()
            cur.close()
            # Calculate matches
            results = []
            for job in jobs:
                title, description, required_skills_text = job
                tfidf = TfidfVectorizer(stop_words='english')
                tfidf_matrix = tfidf.fit_transform([description, resume_text])
                similarity_score = round(cosine_similarity(tfidf_matrix[1], tfidf_matrix[0])[0][0]*100,2)
                # Skill gap
                required_skills_list = [s.strip().lower() for s in required_skills_text.split(',')] if required_skills_text else []
                matched_skills = [skill for skill in extracted_skills if skill in required_skills_list]
                missing_skills = [skill for skill in required_skills_list if skill not in extracted_skills]
                # Interview readiness
                skills_match_percent = (len(matched_skills)/len(required_skills_list))*100 if required_skills_list else 100
                readiness_score = round((skills_match_percent*0.6) + (similarity_score*0.4),2)
                # Career roadmap
                roadmap = generate_career_roadmap(missing_skills)
                results.append({
                    'title': title,
                    'similarity': similarity_score,
                    'matched_skills': matched_skills,
                    'missing_skills': missing_skills,
                    'readiness_score': readiness_score,
                    'roadmap': roadmap
                })
            # Sort by readiness
            results.sort(key=lambda x: x['readiness_score'], reverse=True)
            return render_template('upload.html', results=results, skills=extracted_skills)
        else:
            flash("Only PDF and DOCX files allowed!", "danger")
            return redirect('/upload')
    return render_template('upload.html')

@app.route('/logout')
def logout():
    session.pop('user', None)
    flash("Logged out successfully!", "info")
    return redirect('/')

# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)