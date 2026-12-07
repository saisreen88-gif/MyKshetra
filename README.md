# KSHETRA – Crop Stress and Irrigation Priority Decision Support System

## 1. Project Overview

KSHETRA is a machine-learning-based Crop Stress and Irrigation Priority Decision Support System designed to help Irrigation Water Managers monitor crop-stress conditions across registered agricultural fields.

The system analyzes field information and weather conditions to estimate crop-stress risk and identify fields that may require irrigation attention.

The main objective is to support better irrigation planning and prioritization when water resources are limited.

## 2. Problem Statement

Agricultural fields may experience different levels of crop stress due to variations in soil moisture, temperature, humidity, rainfall, crop type and growth stage.

When irrigation water is limited, it becomes difficult for managers to identify which fields should receive attention first.

KSHETRA addresses this problem by providing centralized field monitoring, machine-learning-based risk estimation and irrigation priority information.

## 3. Proposed Solution

KSHETRA provides a dashboard through which Irrigation Water Managers can:

- Monitor registered fields across selected districts and villages.
- View field-wise crop-stress predictions.
- Identify High, Medium and Low crop-stress risk levels.
- Analyze village-wise risk distribution.
- Monitor soil moisture trends.
- View weather information.
- Check available irrigation water.
- Identify irrigation priorities.
- Record actions taken for individual fields.
- Use the dashboard in English, Telugu and Hindi.

The system retrieves available field information from the database and combines it with weather information to generate updated predictions. Managers do not need to manually enter prediction inputs for every field.

## 4. Technology Stack

### Frontend
- HTML
- CSS
- JavaScript

### Backend
- Python
- FastAPI

### Machine Learning
- Random Forest Classifier
- Scikit-learn
- Pandas
- NumPy
- Joblib / Pickle

### Database
- TiDB Cloud (MySQL-compatible database)

### External Integration and Deployment
- Weather API
- Render (Backend Deployment)
- GitHub (Version Control)

## 5. Machine Learning Approach

The project uses a Random Forest classification model to estimate crop-stress risk.

The model uses the following 11 input features:

1. Crop Type
2. Soil Type
3. Growth Stage
4. Irrigation Source
5. Days Since Last Irrigation
6. Past Stress Events
7. Soil Moisture Percentage
8. Temperature
9. Humidity
10. Rainfall During the Last 7 Days
11. Rainfall Forecast for the Next 3 Days

The dataset contains approximately 5,000 records and is used for model training and evaluation.

The trained model is saved as `crop_stress_model.pkl` and loaded by the backend for predictions. The backend does not retrain the model during prediction refresh.

The model classifies crop-stress risk into:

- High
- Medium
- Low

### Model Evaluation

- Test Accuracy: Approximately 71%
- Cross-validation F1 Score: Approximately 0.697

These results represent evaluation on the available dataset and do not establish real-world field accuracy.

## 6. System Architecture

The overall workflow is:

1. The manager accesses the web dashboard.
2. JavaScript communicates with the FastAPI backend.
3. The backend retrieves registered field information from the TiDB database.
4. Weather information is obtained through an external weather API.
5. Available field and weather information is processed for prediction.
6. The trained Random Forest model estimates crop-stress risk.
7. Prediction results are stored and retrieved by the backend.
8. The dashboard displays field-wise and village-wise information.
9. Managers can review irrigation priorities and record actions taken.

## 7. Database

The project uses a TiDB Cloud database with MySQL compatibility.

Important database tables include:

- Districts
- Villages
- Fields
- Field_Observations
- Predictions
- Field_Actions

These tables support field registration, geographical organization, field observations, prediction records and action tracking.

## 8. Dashboard Features

### District and Village Monitoring
Displays field information and crop-stress risk distribution across selected districts and villages.

### Field-wise Monitoring
Displays field ID, crop type, field area, soil moisture, temperature, available water, predicted risk and irrigation priority.

### Soil Moisture Analysis
Displays average soil moisture and historical moisture trends.

### Weather Information
Provides weather-related information to support crop-stress estimation.

### Water Availability
Displays available irrigation water information.

### Action Tracking
Allows managers to record actions taken for individual fields.

### Multilingual Support
Supports English, Telugu and Hindi.

## 9. Limitations

- Prediction quality depends on the accuracy and availability of field and weather information.
- Soil moisture and other field observations may require periodic updates.
- The current model estimates crop-stress risk based on its available input features.
- It does not directly diagnose plant diseases, pests or nutrient deficiencies.
- Model performance needs further validation using real-world agricultural data.

## 10. Future Enhancements

- Integration of IoT soil-moisture sensors.
- More frequent field-data collection and updates.
- Improved model performance using larger real-world datasets.
- Additional agricultural parameters.
- Improved irrigation recommendation mechanisms.
- Expansion to additional districts and villages.

## 11. Project Objective

KSHETRA aims to support Irrigation Water Managers in identifying fields that may require irrigation attention, monitoring crop-stress conditions and making more informed decisions about limited water resources.