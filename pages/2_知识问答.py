# pages/文档问答.py

import streamlit as st

from components.page_head import render_page_header
from css import hide
from userLogin import authenticator
from appUtils.ragflow_client import RAGFlowClient

USER_AVATAR = "images/user_icon.png"
BOT_AVATAR = "images/bot_icon.png"

# 隐藏右上角streamlit标识
hide()

# --- 页面守卫 ---
authenticator.page_guard()

# --- 页面基础配置 ---
st.set_page_config(
    layout="wide",
    page_title="知识问答",
    initial_sidebar_state="expanded"
)

render_page_header("知识问答")

# --- 初始化 RAGFlow 客户端 ---
@st.cache_resource
def get_ragflow_client():
    """缓存 RAGFlow 客户端实例。"""
    base_url = st.secrets.get("RAGFLOW_BASE_URL")
    api_key = st.secrets.get("RAGFLOW_API_KEY")
    chat_id = st.secrets.get("RAGFLOW_CHAT_ID")
    model_name = "deepseek-llm:7b-chat"

    if not all([base_url, api_key, chat_id]):
        st.error("RAGFlow 服务配置不完整。")
        st.stop()

    return RAGFlowClient(
        base_url=base_url,
        api_key=api_key,
        chat_id=chat_id,
        model_name=model_name
    )


client = get_ragflow_client()

# --- 问答界面 ---

if "doc_messages" not in st.session_state:
    st.session_state.doc_messages = []

# 显示历史消息
for msg in st.session_state.doc_messages:
    if msg["role"] == "user":
        avatar_to_use = USER_AVATAR
    else:
        avatar_to_use = BOT_AVATAR

    with st.chat_message(msg["role"], avatar=avatar_to_use):
        st.write(msg["content"])

# 清空对话按钮
if len(st.session_state.doc_messages) > 1:
    if st.button("🔄 新建对话"):
        st.session_state.doc_messages = []
        st.rerun()

# 接收新问题
if question := st.chat_input("就您上传的文档内容进行提问..."):
    # 1. 添加用户问题到历史并用头像显示
    st.session_state.doc_messages.append({"role": "user", "content": question})
    st.chat_message("user", avatar=USER_AVATAR).write(question)

    # 2. 立即创建带头像的助手消息框，并在内部显示 spinner
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        with st.spinner("正在检索文档并思考..."):
            # 将完整的对话历史发送给 RAGFlow
            answer = client.ask_question(messages=st.session_state.doc_messages)

    # 3. 将 AI 最终回答添加到历史
    st.session_state.doc_messages.append({"role": "assistant", "content": answer})

    # 4. Rerun 来显示最终回答 (这将替换掉上面的 spinner 消息)
    st.rerun()


# 自定义蓝色按钮的CSS
st.markdown("""
     <style>
         div.stButton > button:first-child {
            background-color: #ECF5FF; /* 非常淡的蓝色背景 */
            color: #409EFF;/* 主蓝色文字 */
            border: none; /* 无边框，更简洁 */
            border-radius: 0.5rem;
         }
         div.stButton > button:first-child:hover {
             background-color: #66b1ff; /* 鼠标悬停时稍亮 */
             color: white;
             border: none;
         }
     </style>""", unsafe_allow_html=True)

