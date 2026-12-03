import os
import gdown
import streamlit as st
import tensorflow as tf
import numpy as np
import cv2
from PIL import Image

IMG_SIZE = 224
CLASS_NAMES = [
    "Normal (Poumons Sains)",
    "Pneumonie (Infection Bactérienne/Virale)",
    "Tuberculose Pulmonaire (Suspicion TB)"
]

MODEL_PATH = "lung_assistant_3class.keras"
DRIVE_FILE_ID = "1VbUFqptPHPLzc_qd2uChZ8OCA85IQk1p"

# Download the trained model from Google Drive on first launch and cache it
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

st.set_page_config(page_title="Chest X-Ray AI Assistant", page_icon="🫁", layout="centered")
st.title("🫁 Assistant IA de Dépistage Radiologique")
st.caption("Outil d'aide à la décision médicale : **Normal** vs **Pneumonie** vs **Tuberculose Pulmonaire**")

uploaded_file = st.file_uploader("Importer une Radiographie Thoracique (PNG / JPG)", type=["png", "jpg", "jpeg"])

if uploaded_file is not None:
    with st.spinner("Chargement du modèle IA et analyse en cours..."):
        model = load_trained_model()
        raw_image = Image.open(uploaded_file).convert("RGB")
        img_array = tf.keras.utils.img_to_array(raw_image)
        padded_img = tf.image.resize_with_pad(img_array, IMG_SIZE, IMG_SIZE)
        input_batch = tf.expand_dims(padded_img, 0)

        probs = model.predict(input_batch)[0]
        top_idx = int(np.argmax(probs))
        confidence = probs[top_idx] * 100

    col1, col2 = st.columns(2)
    with col1:
        st.image(np.uint8(padded_img.numpy()), caption="Radiographie Pré-traitée (Format Préservé)", use_container_width=True)
    with col2:
        if top_idx != 0:
            heatmap = make_gradcam_heatmap(input_batch, model)
            cam_image = overlay_heatmap(padded_img.numpy(), heatmap)
            st.image(cam_image, caption="Zone d'Attention IA (Carte Thermique Grad-CAM)", use_container_width=True)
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

    st.markdown("---")
    st.caption(
        "⚠️ **Avertissement Médical :** Cet outil est destiné uniquement à l'aide au dépistage et à la décision clinique. "
        "Aucune donnée patient n'est conservée. Le diagnostic définitif doit obligatoirement être confirmé par un médecin qualifié."
    )
