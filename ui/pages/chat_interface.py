import streamlit as st
import requests
from ultralytics import YOLO
from PIL import Image
import psycopg2
import funcoes as f
    
def title():
    st.markdown(
        "<h1 style='text-align: center'>Chat<span style='color:blue;'>RAD</span>: Assistente de Análise de Radiografias Torácicas 🩻</h1>", 
        unsafe_allow_html=True
    )

def botao_logout():
    col_vazia, col_botao = st.columns([85, 15])
    with col_botao:
        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.switch_page("cadastro.py")

# Armazenar o histórico de mensagens
def store_message(type_user, prompt, buttons=None):
    if "exists_button" not in st.session_state:
        st.session_state["exists_button"] = False
    new_msg = {"sender": type_user, "message": prompt}
    if "msg" in st.session_state:
        msg = st.session_state["msg"]
        #se houver botoes, cria nova chave e valor para o botao
        if buttons:
            st.session_state["exists_button"] = True
            new_msg["buttons"] = buttons
        else:
            st.session_state["exists_button"] = False
    else:
        msg = []
        st.session_state["msg"] = msg

    msg.append(new_msg)
    return msg

# Cria os balões de texto do chat
def create_ballon(type_user, image, message):
    with st.chat_message(type_user, avatar=image):
        st.write(message)

def get_rasa_responses(prompt):
    # Definição do endereço do RASA
    rasa_url = "http://127.0.0.1:5005/webhooks/rest/webhook"
    sender = str(st.session_state.get("usuario_id", "user_1"))
    payload = {"sender": sender, "message": prompt}

    try:
        #tenta enviar o payload para o rasa por JSON e ja transforma em uma lista python
        response = requests.post(rasa_url, json=payload)
        return response.json()
    except:
        return [{"text": "Erro: O servidor Rasa está offline. 🔴"}]

def get_service_entity():
    sender = str(st.session_state.get("usuario_id", "user_1"))
    url = f"http://127.0.0.1:5005/conversations/{sender}/tracker"
    try:
        response = requests.get(url)
        data = response.json()
        
        entities = data.get("latest_message", {}).get("entities", [])
        
        if entities:
            return entities[0].get("value")
            
        return None
    except Exception as e:
        print(f"Erro ao acessar Tracker: {e}")
        return None
    
def get_service_intent():
    sender = str(st.session_state.get("usuario_id", "user_1"))
    url = f"http://127.0.0.1:5005/conversations/{sender}/tracker"
    try:
        response = requests.get(url)
        data = response.json()
        
        intents = data.get("latest_message", {}).get("intent", {})
        
        if intents:
            return intents.get("name")

        return None
    except Exception as e:
        print(f"Erro ao acessar Tracker: {e}")
        return None

def patologico_image(arq_image, modelo_patologico):
    image_pil = Image.open(arq_image)
    result = modelo_patologico(image_pil)
    image_process = result[0].plot()
    st.image(image_process,caption=f"Análise de: {arq_image.name}", use_container_width=True)
    store_message("assistant", f"Análise concluída para {arq_image.name}.")

def send_feedback(cursor, c):
    if "usuario_id" not in st.session_state:
        st.error("Sessão expirada. Faça login novamente.")
        return
    else:
        id = st.session_state.usuario_id
        comentario = st.text_area("Digite aqui seu comentário sobre o atendimento:", key="campo_comentario_fb")
        if st.button("Confirmar Envio"):
            try:
                 cursor.execute(
                    "INSERT INTO feedback (fk_usuario_id, comentario) VALUES (%s, %s)",
                    (id, comentario))
                 c.commit()
                 st.success("Feedback enviado!")
            except Exception as e:
                st.error(f"Erro ao enviar feedback: {e}")

def main():
    st.set_page_config(page_title="ChatRAD", page_icon="🤖")
    c = f.conexao()
    cursor = c.cursor()
    botao_logout()
    title()
    if "msg" not in st.session_state:
        st.session_state["msg"] = []
    msg = st.session_state["msg"]

    intent = get_service_intent()
    if intent == "fechamento_atendimento":
        st.session_state["aguardando_feedback"] = True

    for i, m in enumerate(msg):
        # mensagem do usuário na tela
        if m["sender"] == "user":
            create_ballon(m["sender"], "https://cdn-icons-png.flaticon.com/512/9439/9439123.png", m["message"])
        # mensagem do assistente na tela
        else:
            create_ballon(m["sender"], "https://cdn-icons-png.flaticon.com/512/10817/10817299.png", m["message"])
            if "buttons" in m:
                for btn in m["buttons"]:
                    if st.button(btn["title"], use_container_width=True, key=f"{btn['payload']}_{i}"):
                        store_message("user", btn["title"])
                        response = get_rasa_responses(btn["payload"])
                        for r in response:
                           store_message("assistant", r.get("text", ""), r.get("buttons"))
                        st.rerun()
                entity_image = ["laudo", "patologico", "similar"]
                entity = get_service_entity()
                print(f"Intent: {intent}, Entity: {entity}")
                if entity in entity_image:
                    uploaded_files = st.file_uploader("Agora envie os exames aqui para prosseguir o atendimento: ", accept_multiple_files=True, type=["jpg", "png"], key=f"upload_{i}")
                    if uploaded_files:
                        st.success("imagem(ns) carregada(s) com sucesso!")
                        if st.button("Enviar exames", key=f"btn_enviar_{i}"):
                            with st.spinner("Analisando..."):
                                if entity == "patologico":
                                    print("Modelo sendo carregado")
                                    modelo_patologico = YOLO('modules/best.pt')
                                    for arq_image in uploaded_files:
                                        patologico_image(arq_image, modelo_patologico)
                                if entity == "laudo":
                                    st.write("modulo não implementado ainda")
                                if entity == "similar":
                                    st.write("módulo não implementado ainda")
                
    if st.session_state.get("aguardando_feedback"):
        send_feedback(cursor, c)             

    prompt = st.chat_input("Como o ChatRAD pode ajudar hoje?")
    # se alguma mensagem foi enviada:
    if prompt:
            # recebe a ultima mensagem adcionada no histórico de mensagens
            msg = store_message("user", prompt)

            #msg de resposta,
            response = get_rasa_responses(prompt)
            for r in response:
                store_message("assistant", r.get("text", ""), r.get("buttons"))
            st.rerun()
if __name__ == "__main__":
    main()
    


    


