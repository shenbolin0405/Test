import streamlit as st
import base64
import requests
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5

from css import hide

# --- 新增导入 ---

# --- 后端服务URL ---
# 注意：我们现在有两个URL
BACKEND_BASE_URL = "http://127.0.0.1:8000"
LOGIN_URL = f"{BACKEND_BASE_URL}/login"
PUBLIC_KEY_URL = f"{BACKEND_BASE_URL}/auth/public-key"


def get_public_key_from_backend():
    """从后端获取RSA公钥。"""
    try:
        response = requests.get(PUBLIC_KEY_URL, timeout=5)
        response.raise_for_status() # 如果请求失败则抛出异常
        # 将公钥存储在session_state中，避免每次都请求
        st.session_state['public_key'] = response.json()['publicKey']
        return st.session_state['public_key']
    except requests.exceptions.RequestException as e:
        st.error(f"无法获取加密密钥: {e}")
        return None


def encrypt_password(public_key_str, password):
    """使用 PKCS#1 v1.5 公钥加密密码。"""  # <-- 修改注释
    try:
        key = RSA.import_key(public_key_str)

        # --- 关键修复：使用 PKCS#1 v1.5 ---
        cipher = PKCS1_v1_5.new(key)

        encrypted_bytes = cipher.encrypt(password.encode('utf-8'))
        return base64.b64encode(encrypted_bytes).decode('utf-8')
    except Exception as e:
        # <-- 修改日志
        print(f"使用 PKCS#1 v1.5 加密时出错: {e}")
        return None


def initialize_session_state():
    """初始化所有需要的 session state 键。"""
    if 'logged_in' not in st.session_state:
        st.session_state['logged_in'] = False
    if 'username' not in st.session_state:
        st.session_state['username'] = ''
    if 'user_role' not in st.session_state:
        st.session_state['user_role'] = ''


def is_logged_in():
    """检查用户是否已登录。"""
    return st.session_state.get('logged_in', False)


def _check_backend_credentials(username, password):
    """
    获取公钥，加密密码，然后发送到后端进行验证。
    """
    # 1. 获取公钥
    public_key = st.session_state.get('public_key') or get_public_key_from_backend()
    if not public_key:
        return {"success": False, "message": "无法从服务器获取安全配置。"}

    # 2. 加密密码
    encrypted_password = encrypt_password(public_key, password)
    if not encrypted_password:
        return {"success": False, "message": "客户端加密失败。"}

    # 3. 发送加密后的凭证
    try:
        response = requests.post(
            LOGIN_URL,
            json={"username": username, "password": encrypted_password},  # 发送加密后的密码
            timeout=5
        )
        if response.status_code == 200:
            return response.json()
        else:
            error_detail = response.json().get('detail', '未知错误')
            return {"success": False, "message": f"认证失败: {error_detail}"}
    except requests.exceptions.RequestException as e:
        return {"success": False, "message": f"无法连接认证服务器: {e}"}


def login_form():
    """
    一个单列、上下结构的 Streamlit 登录表单。
    (已根据用户要求，将 Logo 和欢迎语并排显示在顶部)
    """

    # --- 注入自定义 CSS (保持不变) ---
    st.markdown("""
        <style>
            /* 整体容器，模拟卡片效果 */
            .login-container {
                max-width: 800px;
                margin: 50px auto;
                padding: 48px;
                background: white;
                border-radius: 8px;
                border: 1px solid #dadce0;
                box-shadow: 0 1px 2px 0 rgba(60,64,67,0.3), 0 2px 6px 2px rgba(60,64,67,0.15);
            }

            /* 隐藏 Streamlit 的默认表单背景和边框 */
            div[data-testid="stForm"] {
                background: none;
                border: none;
                padding: 0;
            }

            /* "下一步" 按钮的样式 */
            div[data-testid="stForm"] div.stButton > button {
                background-color: #1a73e8; /* Google Blue */
                color: white;
                font-weight: bold;
                border: none;
                border-radius: 4px;
                float: right; /* 让按钮靠右对齐 */
            }
            div[data-testid="stForm"] div.stButton > button:hover {
                background-color: #1b66c9;
                color: white;
            }

            /* 移除输入框外的标签，因为我们用 st.text_input 的 label 参数 */
            label.st-ae { display: none; }
        </style>
    """, unsafe_allow_html=True)

    # --- 页面主体布局 ---

    # --- ！！！修改点：使用 Columns 让 Logo 和 欢迎语 并排 ---
    col1, col2 = st.columns([1, 2], vertical_alignment="center")

    with col1:
        # 1. Logo 放在左列
        st.image("./images/logo.jpg", width=210)

    with col2:
        # 2. 欢迎语放在右列，并调整样式使其垂直居中
        st.markdown(
            "<h3 style='text-align: left; margin: 0;'>欢迎使用数据赋能平台</h3>",
            unsafe_allow_html=True
        )

    # 增加一点垂直间距
    st.markdown("<br>", unsafe_allow_html=True)

    # --- 表单内容 (原 col2) ---
    with st.form("login_form_google_style"):
        username = st.text_input("用户名", key="username_input")
        password = st.text_input("密码", type="password", key="password_input")

        st.markdown("<br>", unsafe_allow_html=True)  # 增加垂直间距

        # 按钮通过CSS的 float: right 靠右
        submitted = st.form_submit_button("登录")

        if submitted:
            if not username or not password:
                st.warning("请输入用户名和密码。")
                return

            auth_response = _check_backend_credentials(username, password)

            if auth_response.get("success"):
                st.session_state['username'] = username
                st.session_state['logged_in'] = True
                st.session_state['user_role'] = auth_response.get("role")
                st.session_state['user_id'] = auth_response.get("user_id")
                st.switch_page("pages/1_数据查询.py")
            else:
                st.error(auth_response.get("message", "登录失败，请重试。"))

    # 关闭外层容器
    st.markdown('</div>', unsafe_allow_html=True)



def logout():
    """
    【美化版】在侧边栏顶部，以更小的字号、并排的形式渲染欢迎信息和退出按钮。
    """

    # 1. 在侧边栏中创建一个容器，以便后续可以添加分隔线
    with st.sidebar.container():

        #    - vertical_alignment="center" 确保内容垂直居中
        col1, col2 = st.columns([2, 1], vertical_alignment="center")

        # 4. 在第一列中显示应用了CSS类名的欢迎信息
        with col1:
            st.markdown(
                f"<p class='welcome-text'>欢迎, <strong>{st.session_state.get('username', '用户')}</strong>!</p>",
                unsafe_allow_html=True
            )

        # 5. 在第二列中显示退出按钮
        with col2:
            if st.button("退出", key="sidebar_logout_button", use_container_width=True):
                # 清理所有会话状态
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()
def page_guard():
    """
    一个页面守卫函数，应该在每个 Streamlit 页面的开头调用。
    它会检查登录状态，如果用户未登录，则显示登录表单并停止页面执行。
    """
    # 1. 确保 session state 已初始化
    initialize_session_state()

    # 2. 检查用户是否已登录
    if is_logged_in():
        # 如果已登录，就在侧边栏显示欢迎信息和登出按钮
        logout()
    else:
        # 3. 如果未登录，显示一个提示，然后显示登录表单
        st.warning("请先登录才能访问此页面。")
        st.switch_page("app.py")