from fastapi import FastAPI, HTTPException, Path
from fastapi.middleware.cors import CORSMiddleware
import mysql.connector
from mysql.connector import Error
from pydantic import BaseModel
from typing import Optional, List
import uvicorn

app = FastAPI(title="Job Posting and Application Portal - Assignment 2")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins, change in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '1234',  # YOUR MYSQL PASSWORD
    'database': 'hr_system',
    'port': 3306
}


def get_db_connection():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        return connection
    except Error as err:
        raise HTTPException(status_code=500, detail=f"DB connection failed: {err}")


# Pydantic Models
class Candidate(BaseModel):
    id: Optional[int] = None
    name: str
    email: str
    phone_number: str
    current_status: str
    resume_link: Optional[str] = None


class Job(BaseModel):
    id: Optional[int] = None  # <-- Fix here: add "= None"
    title: str
    description: Optional[str] = None
    required_skills: Optional[str] = None
    recruiter_id: Optional[int] = None


class Application(BaseModel):
    id: Optional[int] = None
    candidate_id: int
    job_id: int
    status: Optional[str] = "Applied"


# Initialize DB tables
def init_database():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                email VARCHAR(255) UNIQUE NOT NULL,
                phone_number VARCHAR(20),
                current_status VARCHAR(100),
                resume_link TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                title VARCHAR(255) NOT NULL,
                description TEXT,
                required_skills TEXT,
                recruiter_id INT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                candidate_id INT,
                job_id INT,
                status VARCHAR(50) DEFAULT 'Applied',
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id) ON DELETE CASCADE,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            )
        """)
        conn.commit()
        cursor.close()
        conn.close()
        print("✅ Database tables ready!")
    except Error as err:
        print(f"❌ Error initializing database: {err}")


init_database()


# API Endpoints
@app.post("/api/jobs", response_model=Job)
async def create_job(job: Job):
    if not job.title:
        raise HTTPException(status_code=400, detail="Job title is required")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO jobs (title, description, required_skills, recruiter_id)
        VALUES (%s, %s, %s, %s)
    """, (job.title, job.description, job.required_skills, job.recruiter_id))
    conn.commit()
    cursor.execute("SELECT * FROM jobs WHERE id = LAST_INSERT_ID()")
    new_job = cursor.fetchone()
    cursor.close()
    conn.close()
    return {
        "id": new_job[0],
        "title": new_job[1],
        "description": new_job[2],
        "required_skills": new_job[3],
        "recruiter_id": new_job[4]
    }


@app.get("/api/candidates", response_model=List[Candidate])
async def list_candidates():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM candidates ORDER BY created_at DESC")
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    return data


@app.post("/api/candidates", response_model=Candidate)
async def create_candidate(candidate: Candidate):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO candidates (name, email, phone_number, current_status, resume_link)
        VALUES (%s, %s, %s, %s, %s)
    """, (candidate.name, candidate.email, candidate.phone_number, candidate.current_status, candidate.resume_link))
    conn.commit()
    cursor.execute("SELECT * FROM candidates WHERE id = LAST_INSERT_ID()")
    new_candidate = cursor.fetchone()
    cursor.close()
    conn.close()
    return {
        "id": new_candidate[0],
        "name": new_candidate[1],
        "email": new_candidate[2],
        "phone_number": new_candidate[3],
        "current_status": new_candidate[4],
        "resume_link": new_candidate[5]
    }


@app.get("/api/jobs", response_model=List[Job])
async def list_jobs():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM jobs ORDER BY created_at DESC")
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    return data


@app.get("/api/applications", response_model=List[Application])
async def list_applications():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM applications ORDER BY applied_at DESC")
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    return data


@app.post("/api/applications", response_model=Application)
async def create_application(application: Application):
    if not application.candidate_id or not application.job_id:
        raise HTTPException(status_code=400, detail="candidate_id and job_id are required")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO applications (candidate_id, job_id, status)
            VALUES (%s, %s, %s)
        """, (application.candidate_id, application.job_id, application.status))
        conn.commit()
        cursor.execute("SELECT * FROM applications WHERE id = LAST_INSERT_ID()")
        new_application = cursor.fetchone()
        if not new_application:
            raise HTTPException(status_code=500, detail="Failed to fetch new application record")
    except Error as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    finally:
        cursor.close()
        conn.close()
    return {
        "id": new_application[0],
        "candidate_id": new_application[1],
        "job_id": new_application[2],
        "status": new_application[3],
    }


# New endpoint to get candidates for specific job
@app.get("/api/jobs/{job_id}/candidates", response_model=List[Candidate])
async def get_candidates_for_job(job_id: int = Path(..., description="The ID of the job")):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT c.*
        FROM candidates c
        JOIN applications a ON c.id = a.candidate_id
        WHERE a.job_id = %s
        ORDER BY a.applied_at DESC
    """, (job_id,))
    candidates = cursor.fetchall()
    cursor.close()
    conn.close()
    return candidates


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8001, reload=True)
