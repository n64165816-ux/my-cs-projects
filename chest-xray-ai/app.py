import os
import tempfile
from datetime import datetime
import gdown
import streamlit as st
import tensorflow as tf
import numpy as np
import cv2
from PIL import Image
from fpdf import FPDF

IMG_SIZE = 224
CLASS_NAMES = [
    "Normal (Poumons Sains)",
    "Pneumonie (Infection Bactérienne/Virale)",
    "Tuberculose Pulmonaire (Suspicion TB)"
]

MODEL_PATH = "lung_assistant_3class.keras"
DRIVE_FILE_ID = "1VbUFqptPHPLzc_qd2uChZ8OCA85IQk1p"

@st.cache_resource
def load_trained_model():
    if not os.path.exists(MODEL_PATH):
        gdown.download(id=DRIVE_FILE_ID, output=MODEL_PATH, quiet=False)
    return tf.keras.models.load_model(MODEL_PATH)

def make_gradcam_heatmap(img_array, model, last_conv_layer_name="conv5_block16_concat"):
    grad_model = tf.keras.models.Model(
        model.inputs,
        [model.get_layer(last_conv_layer_name).output, model.output]
    )
    with tf.GradientTape() as tape:
        last_conv_output, preds = grad_model(img_array)
        pred_index = tf.argmax(preds[0])
        class_channel = preds[:, pred_index]

    grads = tape.gradient(class_channel, last_conv_output)
    pooled_grads = tf.reduce_mean(grads, axis=(0, 1, 2))
    last_conv_output = last_conv_output[0]
    heatmap = last_conv_output @ pooled_grads[..., tf.newaxis]
    heatmap = tf.squeeze(heatmap)
    heatmap = tf.maximum(heatmap, 0) / (tf.math.reduce_max(heatmap) + 1e-8)
    return heatmap.numpy()

def overlay_heatmap(padded_img_np, heatmap, alpha=0.4):
    heatmap_resized = cv2.resize(heatmap, (IMG_SIZE, IMG_SIZE))
    heatmap_uint8 = np.uint8(255 * heatmap_resized)
    heatmap_color = cv2.applyColorMap(heatmap_uint8, cv2.COLORMAP_JET)
    heatmap_color = cv2.cvtColor(heatmap_color, cv2.COLOR_BGR2RGB)
    return np.uint8(padded_img_np * (1 - alpha) + heatmap_color * alpha)

def generate_medical_pdf(patient_id, patient_age, patient_sex, orig_np, cam_np, probs, top_idx):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(20, 60, 120)
    pdf.cell(0, 10, "RAPPORT DE DEPISTAGE RADIOLOGIQUE (IA)", ln=True, align="C")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 100, 100)
    now_str = datetime.now().strftime("%d/%m/%Y a %H:%M")
    pdf.cell(0, 6, f"Date de l'examen : {now_str} | Systeme d'aide au diagnostic (DenseNet121)", ln=True, align="C")
    pdf.ln(6)

    # Patient Info Box
    pdf.set_draw_color(200, 200, 200)
    pdf.set_fill_color(245, 248, 252)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, " Informations Patient", border=1, ln=True, fill=True)
    pdf.set_font("Helvetica", "", 10)
    p_id_txt = patient_id.strip() if patient_id.strip() else "Non renseigne (Anonyme)"
    p_age_txt = f"{patient_age} ans" if patient_age > 0 else "Non renseigne"
    pdf.cell(0, 8, f" ID / Reference : {p_id_txt}    |    Age : {p_age_txt}    |    Sexe : {patient_sex}", border=1, ln=True)
    pdf.ln(6)

    # Save temporary images to embed in PDF
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f1, tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f2:
        Image.fromarray(orig_np).save(f1.name)
        Image.fromarray(cam_np).save(f2.name)
        orig_path, cam_path = f1.name, f2.name

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(95, 7, "Radiographie Thoracique (Format Preserve)", align="C")
    pdf.cell(95, 7, "Zone d'Attention IA (Carte Grad-CAM)", align="C", ln=True)

    y_img = pdf.get_y()
    pdf.image(orig_path, x=22, y=y_img, w=70, h=70)
    pdf.image(cam_path, x=118, y=y_img, w=70, h=70)
    pdf.set_y(y_img + 74)

    os.remove(orig_path)
    os.remove(cam_path)

    # Probabilities Table
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, " Resultats de l'Analyse IA", border=1, ln=True, fill=True)
    pdf.set_font("Helvetica", "", 10)
    labels_clean = [
        "Normal (Poumons Sains)",
        "Pneumonie (Infection)",
        "Tuberculose Pulmonaire (Suspicion TB)"
    ]
    for i, label in enumerate(labels_clean):
        pdf.cell(130, 8, f" {label}", border=1)
        pdf.cell(60, 8, f" {probs[i] * 100:.1f} %", border=1, ln=True, align="R")
    pdf.ln(6)

    # Clinical Orientation
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, " Orientation Clinique", border=1, ln=True, fill=True)
    pdf.set_font("Helvetica", "", 10)
    conf = probs[top_idx] * 100
    if top_idx == 2:
        rec_text = (
            f"FORTE SUSPICION DE TUBERCULOSE ({conf:.1f}%).\n"
            "- Conduite a tenir : Realiser un test de confirmation bacteriologique (GeneXpert MTB/RIF ou recherche de BAAR dans les crachats).\n"
            "- Mesures : Envisager l'isolement respiratoire en attendant les resultats."
        )
    elif top_idx == 1:
        rec_text = (
            f"ASPECT COMPATIBLE AVEC UNE PNEUMONIE ({conf:.1f}%).\n"
            "- Conduite a tenir : Correler avec le tableau clinique (fievre, auscultation) et le bilan biologique (NFS, CRP)."
        )
    else:
        rec_text = (
            f"RADIOGRAPHIE THORACIQUE NORMALE ({conf:.1f}%).\n"
            "- Aucun foyer parenchymateux actif detecte par le modele."
        )
    pdf.multi_cell(0, 6, rec_text, border=1)
    pdf.ln(8)

    # Signature & Disclaimer
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Cachet et Signature du Medecin :", ln=True, align="R")
    pdf.ln(12)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(110, 110, 110)
    pdf.multi_cell(
        0, 4,
        "Avertissement Medical : Ce rapport est genere par un outil d'intelligence artificielle d'aide au depistage. "
        "Il ne remplace pas l'interpretation d'un medecin radiologue ni les examens biologiques de confirmation."
    )

    return bytes(pdf.output())

# --- Streamlit UI ---
st.set_page_config(page_title="Chest X-Ray AI Assistant", page_icon="🫁", layout="centered")
st.title("🫁 Assistant IA de Dépistage Radiologique")
st.caption("Outil d'aide à la décision médicale : **Normal** vs **Pneumonie** vs **Tuberculose Pulmonaire**")

with st.expander("📋 Informations Patient (Optionnel - pour le rapport PDF)"):
    c1, c2, c3 = st.columns([2, 1, 1])
    patient_id = c1.text_input("ID / Réf. Patient", placeholder="Ex: PAT-2026-042")
    patient_age = c2.number_input("Âge", min_value=0, max_value=120, value=0)
    patient_sex = c3.selectbox("Sexe", ["Non précisé", "Homme", "Femme"])

uploaded_file = st.file_uploader("Importer une Radiographie Thoracique (PNG / JPG)", type=["png", "jpg", "jpeg"])

if uploaded_file is not None:
    with st.spinner("Analyse radiologique en cours..."):
        model = load_trained_model()
        raw_image = Image.open(uploaded_file).convert("RGB")
        img_array = tf.keras.utils.img_to_array(raw_image)
        padded_img = tf.image.resize_with_pad(img_array, IMG_SIZE, IMG_SIZE)
        input_batch = tf.expand_dims(padded_img, 0)

        probs = model.predict(input_batch)[0]
        top_idx = int(np.argmax(probs))
        confidence = probs[top_idx] * 100

        orig_uint8 = np.uint8(padded_img.numpy())
        if top_idx != 0:
            heatmap = make_gradcam_heatmap(input_batch, model)
            cam_uint8 = overlay_heatmap(padded_img.numpy(), heatmap)
        else:
            cam_uint8 = orig_uint8

    col1, col2 = st.columns(2)
    with col1:
        st.image(orig_uint8, caption="Radiographie Pré-traitée (Format Préservé)", use_container_width=True)
    with col2:
        if top_idx != 0:
            st.image(cam_uint8, caption="Zone d'Attention IA (Carte Thermique Grad-CAM)", use_container_width=True)
        else:
            st.info("Aucune zone focale anormale détectée (Cliché sain).")

    st.subheader("Probabilités Diagnostiques")
    for i, name in enumerate(CLASS_NAMES):
        st.write(f"**{name} :** {probs[i] * 100:.1f}%")
        st.progress(float(probs[i]))

    st.subheader("Orientation Clinique")
    if top_idx == 2:
        st.error(
            f"⚠️ **FORTE SUSPICION DE TUBERCULOSE ({confidence:.1f}%)**\n\n"
            "• **Conduite à tenir :** Réaliser un test de confirmation bactériologique (**GeneXpert MTB/RIF** ou recherche de BAAR dans les crachats).\n"
            "• **Mesures :** Envisager l'isolement respiratoire en attendant les résultats."
        )
    elif top_idx == 1:
        st.warning(
            f"🩺 **ASPECT COMPATIBLE AVEC UNE PNEUMONIE ({confidence:.1f}%)**\n\n"
            "• **Conduite à tenir :** Corréler avec le tableau clinique (fièvre, auscultation) et le bilan biologique (**NFS, CRP**)."
        )
    else:
        st.success(
            f"✅ **RADIOGRAPHIE THORACIQUE NORMALE ({confidence:.1f}%)**\n\n"
            "• Aucun foyer parenchymateux actif détecté par le modèle."
        )

    # Generate and offer PDF Report download
    pdf_bytes = generate_medical_pdf(patient_id, patient_age, patient_sex, orig_uint8, cam_uint8, probs, top_idx)
    st.download_button(
        label="📄 Télécharger le Rapport Médical (PDF)",
        data=pdf_bytes,
        file_name=f"Rapport_Radiologie_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True
    )

    st.markdown("---")
    st.caption(
        "⚠️ **Avertissement Médical :** Cet outil est destiné uniquement à l'aide au dépistage et à la décision clinique. "
        "Aucune donnée patient n'est conservée. Le diagnostic définitif doit obligatoirement être confirmé par un médecin qualifié."
    )
