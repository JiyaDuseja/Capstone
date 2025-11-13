from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from pymongo import MongoClient
from datetime import datetime
import requests
import smtplib
import numpy as np

from tensorflow.keras.models import load_model
import joblib
from tensorflow.keras.preprocessing import image
from werkzeug.utils import secure_filename
import kagglehub


import os


#import bcrypt

app = Flask(__name__)
app.secret_key = "secretsessionkey"

import os
import subprocess
from tensorflow.keras.models import Sequential, load_model
from tensorflow.keras.layers import Conv2D, MaxPooling2D, Flatten, Dense


MODEL_DIR = 'model/final-bc/'

# Paths
STUDENT_MODEL_PATH = os.path.join(MODEL_DIR, 'burn_classifier_student.keras')  # or .h5 if you prefer
META_LEARNER_PATH = os.path.join(MODEL_DIR, 'meta_learner.keras')
ENSEMBLE_MODEL_PATH = os.path.join(MODEL_DIR, 'ensemble_meta_learner.joblib')


def create_burn_classifier_model():
    """Define CNN architecture exactly as trained."""
    model = Sequential([
        Conv2D(32, (3,3), activation='relu', input_shape=(224,224,3)),
        MaxPooling2D(2,2),
        Conv2D(64, (3,3), activation='relu'),
        MaxPooling2D(2,2),
        Flatten(),
        Dense(128, activation='relu'),
        Dense(3, activation='softmax')  # 3 burn classes
    ])
    return model


def load_models():
    # Load student CNN
    if os.path.exists(STUDENT_MODEL_PATH):
        try:
            student_model = load_model(STUDENT_MODEL_PATH)
            print("Student burn classifier loaded successfully.")
        except Exception as e:
            print("Failed to load student model:", e)
            student_model = None
    else:
        print(f"Warning: {STUDENT_MODEL_PATH} not found!")
        student_model = None

    # Load meta-learner
    if os.path.exists(META_LEARNER_PATH):
        try:
            meta_learner = load_model(META_LEARNER_PATH)
            print("Meta-learner loaded successfully.")
        except Exception as e:
            print("Failed to load meta-learner:", e)
            meta_learner = None
    else:
        print(f"Warning: {META_LEARNER_PATH} not found!")
        meta_learner = None

    # Load ensemble meta-learner (sklearn)
    if os.path.exists(ENSEMBLE_MODEL_PATH):
        try:
            ensemble_meta_learner = joblib.load(ENSEMBLE_MODEL_PATH)
            print("Ensemble meta-learner loaded successfully.")
        except Exception as e:
            print("Warning: Failed to load ensemble meta-learner (skipping).", e)
            ensemble_meta_learner = None
    else:
        print(f"Warning: {ENSEMBLE_MODEL_PATH} not found. Skipping ensemble meta-learner.")
        ensemble_meta_learner = None

    return student_model, meta_learner, ensemble_meta_learner


# Initialize models
student_model, meta_learner, ensemble_meta_learner = load_models()







client= MongoClient("mongodb+srv://jiyaduseja2004_db_user:ahARmDo3klqKc2pO@burndetector.vzfo0hd.mongodb.net/?appName=burndetector")
db = client["burn_detector"]
collectionPatient = db["ouchie_patient"]
collectionDoctor = db["ouchie_doctor"]  
reports = db["reports"]
#for patient data
# sensor_collection = db["LifeSync-sensor-module-data"]   #for sensor data  
# email_collection = db["LifeSync-notifications"] 

IMG_SIZE = (224, 224)
CATEGORIES = ['First-degree', 'Second-degree', 'Third-degree']



def predict_burn(img_path):
    img = image.load_img(img_path, target_size=IMG_SIZE)
    img_array = np.expand_dims(image.img_to_array(img) / 255.0, axis=0)
    pred = student_model.predict(img_array)
    burn_class = np.argmax(pred, axis=1)[0]
    return CATEGORIES[burn_class]

@app.route('/upload', methods=['POST'])
def upload_image():
    file = request.files['file']
    email = session.get('email')  # Assuming user is logged in

    if not file or not email:
        return "No file or user session found", 400

    filename = secure_filename(file.filename)
    upload_path = os.path.join('static/uploads', filename)
    os.makedirs('static/uploads', exist_ok=True)
    file.save(upload_path)

    # Predict burn degree
    prediction = predict_burn(upload_path)

    # Insert into MongoDB
    reports.insert_one({
        "email": email,
        "image_path": upload_path,
        "prediction": prediction,
        "status": "unapproved"
    })

    return "Image uploaded successfully. Awaiting doctor approval."


@app.route('/')
def home():
    return render_template('index.html')



#Trial run
@app.route('/predict', methods=['POST'])
def predict():
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'})

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No filename provided'})

        try:
        # Preprocess image
            img = image.load_img(file, target_size=IMG_SIZE)
            x = image.img_to_array(img)
            x = np.expand_dims(x, axis=0)
            x = x / 255.0  # Normalize to 0-1

        # Predict
            preds = student_model.predict(x)
            burn_class = np.argmax(preds[0])
            result = CATEGORIES[burn_class]

            return jsonify({'burn_category': result})
        except Exception as e:
            return jsonify({'error': str(e)})

@app.route('/goToPatientLogin')
def goToPatientLogin():
    return render_template('patientLogin.html')

@app.route('/goToDoctorLogin')
def goToDoctorLogin():
    return render_template('doctorLogin.html')

@app.route('/patientLogin', methods = ['POST'])
def patientLogin():
    email = request.form['Useremail']
    password = request.form['Userpassword']
    user = collectionPatient.find_one({"email" : email , "password": password})

    if user:
        email = session['email'] = user['email']
        name = session['name'] = user['name']
        age = session['age'] = user['age']
        gender = session['gender'] = user['gender']
        bloodGroup = session['bloodgroup'] = user['bloodgroup']
        doctor = session['DoctorName'] = user['doctor_assigned']
        contact = session['contact'] = user['contact']
        caregiver = session['caregiver'] = user['caregiver']

        return render_template('patientDashboard.html',patientName = name,patientAge = age, patientGender = gender, bloodGroup = bloodGroup, doctorAssigned = doctor, careGiver = caregiver, contact = contact)
    
    else:
        return redirect(url_for('home'))
    
@app.route('/doctorLogin', methods = ['POST'])
def doctorLogin():
    docEmail = request.form['doctorEmail']
    docPassword = request.form['doctorPassword']

    doctor = collectionDoctor.find_one({"email" : docEmail, "password": docPassword})
    
    if doctor:
        docEmail = session['docEmail'] = doctor['email']
        docName = session['docName'] = doctor['name']
        docID = session['docID'] = doctor['docid']
        
        return render_template('doctorDashboard.html',docEmail = docEmail, docName = docName, docID = docID)
    

    else:
        return redirect(url_for('home'))
    
@app.route('/faq')
def faq():
    return render_template('faq.html')

@app.route('/userGuide')
def userGuide():
    return render_template('userGuide.html')

@app.route('/viewProfile')
def viewProfile():
    if 'email' in session:
        return render_template('profile.html',
            patientName = session.get("name"), 
            patientAge = session.get("age"), 
            patientBloodGroup = session.get("bloodgroup"), 
            patientGender = session.get("gender"), 
            patientDoctor = session.get("doctor_assigned"),
            email = session.get("email"), 
            contact = session.get("contact"),   
            caregiver = session.get("caregiver")
        )
    
@app.route('/viewReports')
def viewReports():
    # Fetch all reports (or filter by status if needed)
    reports_list = list(reports.find({"status": "unapproved"}))
    return render_template("doctorReports.html", reports=reports_list)

@app.route('/doctorDashboard')
def doctorDashboard():
    unapproved = list(reports.find({"status": "unapproved"}))
    return render_template('doctorDashboard.html', reports=unapproved)

@app.route('/displaySignupForm')
def displaySignupForm():
    return render_template('patientSignup.html')

@app.route('/patientSignup', methods = ['POST'])
def patientSignup():

    data = {
            "name": request.form['name'],
            "age": request.form['age'],
            "gender": request.form['gender'],
            "bloodgroup": request.form['bloodgroup'],
            "contact": request.form['contact'],
            "caregiver": request.form['caregiver'],
            "doctor_assigned": request.form['doctor_assigned'],
            "email": request.form['email'],
            "password": request.form['password']
        }

    collectionPatient.insert_one(data)
    print("Data written successfully.")

    return render_template("patientLogin.html")
    




    
    

    
@app.route('/createaccount')
def createaccount():
    return render_template('createaccount.html')


@app.route('/createNewPassword', methods = ['POST'])
def createNewPassword():
    newPassword = request.form.get("newPassword")
    confirmPassword = request.form.get("confirmPassword")

    if(newPassword == confirmPassword):
        collection.update_one({}, {"$set":{"password" : newPassword}})
        flash("Password reset successfully!")
        return redirect(url_for('home'))
    else:
        flash("Passwords do not match!")
        return render_template('passwordConfirmation.html')
    

    
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/forgotPassword')
def forgotPassword():
    return render_template('forgotPassword.html')

@app.route('/resetPassword', methods = ['POST'])
def resetPassword():
    entered_email = request.form.get("emailId")
    user_data = collection.find_one()
    if user_data["email"] == entered_email:
        return render_template('passwordConfirmation.html')
    else:
        flash("Incorrect Email ID")
        return render_template('forgotPassword.html')

@app.route('/profile')
def profile():
    if 'email' in session:
        return render_template('profile.html',
            patientName = session.get("name"), 
            patientAge = session.get("age"), 
            patientBloodGroup = session.get("bloodGroup"), 
            patientGender = session.get("gender"), 
            relation = session.get("relation"), 
            email = session.get("email"), 
            contact = session.get("contact"),   
            caregiver = session.get("caregiverName")
        )
    
    else:
        return redirect(url_for('home'))
    
@app.route('/backToDashboard')
def backToDashboard():
    return redirect(url_for('patientDashboard'))

@app.route('/patientDashboard')
def patientDashboard():
    return render_template('patientDashboard.html')    

if (__name__) == '__main__':
    app.run(host="0.0.0.0", port=5001, debug=True)
# source venv/bin/activate
