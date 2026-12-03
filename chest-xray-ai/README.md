# 🫁 Assistant IA de Dépistage Radiologique Thoracique (Chest X-Ray AI)

[![Streamlit App](https://streamlit.io)](https://streamlit.io)
![Python](https://shields.io)
![TensorFlow](https://shields.io)
![Validation Accuracy](https://shields.io)

Outil web d'aide à la décision clinique basé sur le **Deep Learning (Computer Vision)** permettant le tri rapide des radiographies thoraciques en trois catégories :
1. **Normal** (Poumons sains — adultes et pédiatrique)
2. **Pneumonie** (Infection bactérienne / virale)
3. **Tuberculose Pulmonaire** (Suspicion de TB active)

---

## 🎯 Objectif Médical & Cas d'Usage
Dans les centres de santé primaires et zones rurales éloignées des centres de radiologie, ce système agit comme un **outil de second avis rapide (Screening / Triage)** pour le médecin généraliste :
- **Détection rapide (< 1 seconde)** des foyers parenchymateux suspects.
- **Différenciation clinique** entre une pneumonie courante (nécessitant une antibiothérapie) et une suspicion de tuberculose (nécessitant un test de confirmation bactériologique **GeneXpert MTB/RIF** et un isolement).
- **Transparence visuelle (Explainable AI)** grâce aux cartes thermiques **Grad-CAM** qui surlignent les régions pulmonaires ayant influencé la prédiction.
- **Génération automatique d'un rapport médical PDF** prêt à être imprimé ou annexé au dossier patient.

---

## 🧠 Architecture & Méthodologie Technique

### 1. Jeu de Données Équilibré & Anti-Biais (Balanced & Domain-Debiased Dataset)
Pour éviter tout biais lié à l'âge morphologique (thorax adulte vs pédiatrique), le jeu de données a été construit avec une distribution strictement équilibrée (**2 100 clichés** au total : `560 train` / `140 val` par classe) :
- **Normal (`700` clichés) :** Mélange **50 % adultes** (*TB Chest X-ray Database*) et **50 % pédiatriques** (*Chest X-Ray Pneumonia Dataset*).
- **Pneumonie (`700` clichés) :** Clichés confirmés de pneumonie bactérienne et virale.
- **Tuberculose (`700` clichés) :** Clichés confirmés de tuberculose pulmonaire active.

### 2. Prétraitement & Préservation de la Géométrie Pulmonaire
- **Aspect Ratio Preservation (`resize_with_pad`) :** Redimensionnement à `224 × 224` pixels avec ajout de marges noires (padding) afin d'éviter toute déformation anatomique des champs pulmonaires.
- **Data Augmentation Clinique :** Retournement horizontal aléatoire, légères rotations (`±5%`), zoom (`±10%`) et ajustement de contraste (`±10%`).

### 3. Modèle & Entraînement en Deux Phases
- **Backbone :** `DenseNet121` pré-entraîné sur ImageNet (architecture de référence en imagerie thoracique, similaire à *CheXNet*).
- **Tête de classification :** `GlobalAveragePooling2D` → `Dropout(0.4)` → `Dense(3, activation="softmax", L2=0.01)`.
- **Phase 1 (Feature Extraction) :** Entraînement de la tête de classification (`Adam, lr=1e-3`) avec `EarlyStopping` et `ReduceLROnPlateau`.
- **Phase 2 (Fine-Tuning) :** Dégel et affinage des **30 dernières couches convolutives** (`Adam, lr=1e-5`) pour capturer les textures radiologiques fines.

---

## 📊 Performances du Modèle

| Métrique | Score |
| :--- | :--- |
| **Précision de Validation (Validation Accuracy)** | **94.52 %** |
| **Classes Cibles** | `3` (Normal, Pneumonie, Tuberculose) |
| **Temps d'inférence moyen** | `< 1 seconde / cliché` |
| **Explicabilité** | Grad-CAM (`conv5_block16_concat`) |

---

## 🛠️ Structure du Projet
```text
chest-xray-ai/
├── app.py               # Application Web Streamlit (Inférence, Grad-CAM & Export PDF)
├── requirements.txt     # Dépendances Python (TensorFlow-CPU, Streamlit, OpenCV, FPDF2, gdown)
└── README.md            # Documentation technique et clinique du projet
```
*(Le modèle entraîné `lung_assistant_3class.keras` est chargé dynamiquement et mis en cache au démarrage).*

---

## 🔒 Confidentialité & Avertissement Médical
- **Protection des données :** Aucune image radiologique ni donnée patient n'est enregistrée sur le serveur ; l'analyse s'effectue uniquement en mémoire vive (RAM).
- **Avertissement :** Cet outil est conçu strictement comme **aide à la décision médicale**. Il ne remplace en aucun cas l'interprétation d'un médecin radiologue ni les examens bactériologiques de référence (**GeneXpert / recherche de BAAR**).
-
