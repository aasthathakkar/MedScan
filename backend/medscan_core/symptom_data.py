"""
Symptom model data: supported conditions, their curated medicines, and the
everyday / Hinglish phrases the model learns from.

The model (train_symptom_model.py) maps a description of symptoms to one of
CONDITIONS. MedScan then suggests medicines from CONDITION_MEDICINES, never
from the model directly, so it can only ever name medicines from this curated
table. Anything outside the supported conditions is "other": the app says to
see a doctor instead of naming a medicine.

To add a condition: add it to CONDITION_MEDICINES (medicines must exist in the
knowledge base), add 10+ phrases to PHRASES, add test queries to
eval/symptom_queries.csv, retrain, and check eval/evaluate_symptoms.py.
"""

from typing import Dict, List

# Supported conditions -> curated medicines, first-line options first.
# Every name must exist in medscan_core's knowledge base (checked in tests).
CONDITION_MEDICINES: Dict[str, List[str]] = {
    "fever":        ["paracetamol", "ibuprofen"],
    "headache":     ["paracetamol", "ibuprofen", "aspirin"],
    "pain":         ["paracetamol", "ibuprofen", "diclofenac"],
    "allergy":      ["cetirizine", "loratadine", "fexofenadine"],
    "cold":         ["paracetamol", "cetirizine", "vitamin c"],
    "cough":        ["dextromethorphan"],
    "acidity":      ["pantoprazole", "omeprazole"],
    "diarrhea":     ["ors", "loperamide", "zinc"],
    "dehydration":  ["ors"],
    "nausea":       ["domperidone", "ondansetron"],
    "asthma":       ["salbutamol", "montelukast"],
    "infection":    ["amoxicillin", "azithromycin"],
    "diabetes":     ["metformin"],
    "hypertension": ["amlodipine"],
    "cholesterol":  ["atorvastatin"],
    "deficiency":   ["vitamin d", "calcium", "vitamin c", "zinc"],
    "other":        [],
}
CONDITIONS = list(CONDITION_MEDICINES)

# Everyday and Hinglish phrasings. These teach vocabulary that WebMD reviews
# (written in US English) rarely use. Keep them different from the queries
# in eval/symptom_queries.csv, which measure generalisation.
PHRASES: Dict[str, List[str]] = {
    "fever": ["fever", "high fever", "temperature", "running temperature", "feverish", "shivering with fever",
              "body feels hot", "bukhar", "tez bukhar", "halka bukhar", "viral fever", "fever and chills",
              "fever since two days", "high temp"],
    "headache": ["headache", "head ache", "severe headache", "migraine", "head is paining", "sir dard",
                 "sar dard", "pain in head", "forehead pain", "headache and dizziness", "sinus headache"],
    "pain": ["body pain", "body ache", "badan dard", "muscle pain", "back pain", "kamar dard", "joint pain",
             "knee pain", "ghutno mein dard", "tooth pain", "daant dard", "period pain", "menstrual cramps",
             "neck pain", "shoulder ache", "sprain", "swelling and pain", "sore muscles", "pain killer",
             "arthritis pain", "leg cramps", "hand pain"],
    "allergy": ["allergy", "sneezing", "chheenk", "runny nose from dust", "itchy eyes", "itching", "khujli",
                "skin rash", "rashes", "hives", "allergic rhinitis", "pollen allergy", "hay fever",
                "itchy throat allergy", "red itchy skin"],
    "cold": ["cold", "common cold", "sardi", "zukaam", "jukam", "blocked nose", "nose block", "stuffy nose",
             "sore throat", "gale mein kharash", "flu", "viral", "cold and sneezing", "nasal congestion",
             "throat pain with cold"],
    "cough": ["cough", "dry cough", "khasi", "khaansi", "sukhi khansi", "coughing", "cough at night",
              "throat tickle cough", "non stop coughing"],
    "acidity": ["acidity", "acid", "heartburn", "chest burning", "jalan", "pet mein jalan", "gas",
                "gastric", "bloating and acidity", "acid reflux", "burping", "khatti dakar", "indigestion",
                "badhazmi", "stomach burn", "gerd"],
    "diarrhea": ["diarrhea", "diarrhoea", "loose motion", "loose stool", "dast", "pet kharab",
                 "frequent stools", "stomach infection loose motion", "running stomach", "watery motion"],
    "dehydration": ["dehydration", "dehydrated", "ors", "electrolytes", "pani ki kami", "heat stroke weakness",
                    "dry mouth and very thirsty"],
    "nausea": ["nausea", "vomiting", "vomit", "ulti", "ji machlana", "feel sick", "motion sickness",
               "travel sickness", "throw up", "nauseous"],
    "asthma": ["asthma", "wheezing", "breathlessness", "saans phoolna", "saans lene mein taklif",
               "shortness of breath", "tight chest", "inhaler", "asthma attack"],
    "infection": ["throat infection", "ear infection", "kaan dard infection", "sinus infection", "tonsils",
                  "tonsillitis", "pus", "bacterial infection", "antibiotic", "chest infection", "bronchitis"],
    "diabetes": ["diabetes", "sugar", "blood sugar", "sugar badh gaya", "high sugar", "glucose high",
                 "madhumeh", "diabetic"],
    "hypertension": ["high blood pressure", "bp", "high bp", "bp high", "hypertension", "blood pressure",
                     "uchch raktchap"],
    "cholesterol": ["cholesterol", "high cholesterol", "ldl", "triglycerides", "lipid profile high"],
    "deficiency": ["vitamin d deficiency", "vitamin deficiency", "calcium deficiency", "low immunity",
                   "weak immunity", "kamzori", "weak bones", "vitamin c", "zinc deficiency", "low vitamin b12"],
    "other": ["depression", "anxiety", "stress", "insomnia", "neend nahi aati", "weight loss", "obesity",
              "birth control", "pregnancy", "periods late", "acne", "pimples", "hair fall", "dandruff",
              "thyroid", "constipation", "kabz", "urine infection", "uti", "burning urine", "kidney stone",
              "chest pain", "heart attack", "fainting", "seizure", "smoking", "alcohol", "erectile dysfunction",
              "adhd", "bipolar", "panic", "eczema", "psoriasis", "fungal infection", "ringworm",
              "eye infection", "piles", "hernia", "cancer", "covid test", "blood in stool", "pregnant"],
}