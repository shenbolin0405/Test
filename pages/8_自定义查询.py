import pandas as pd
import streamlit as st
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

# --- 导入您的所有工具函数 ---
from appUtils import sql_clean
from appUtils.database_manager import DatabaseManager
from appUtils.db_utils import execute_query
from appUtils.excel_util import generate_excel_file
from appUtils.field import detect_category_in_query, get_table_names_by_category, get_table_information
from appUtils.llm_util import configure_llm
from appUtils.session_manager import init_session_state
from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

USER_AVATAR = "images/user_icon.png"
BOT_AVATAR = "images/bot_icon.png"

# --- 初始化与页面守卫 ---
hide()
authenticator.page_guard()

# --- 页面基础配置 ---
st.set_page_config(
    layout="wide",
    page_title="自定义字段查询",
    initial_sidebar_state="expanded"
)

render_page_header("自定义查询")

# ==============================================================================
#  1. 资源初始化
# ==============================================================================
@st.cache_resource
def get_db_manager_instance():
    """缓存 DatabaseManager 实例"""
    return DatabaseManager()


db_manager = get_db_manager_instance()
if 'db_manager' not in st.session_state:
    st.session_state.db_manager = db_manager


# ==============================================================================
#  2. process_query 函数
# ==============================================================================
def process_query(user_input, db_manager):
    """
    处理用户查询请求，并返回一个包含所有结果的字典。
    """
    try:
        detected_category, category_fields = detect_category_in_query(user_input)
        detected_tables = get_table_names_by_category(detected_category)

        if not detected_tables:
            return {"error": "未能在您的问题中检测到已注册的自定义类别，请检查输入或在管理功能中定义。"}

        table_info = get_table_information(detected_tables, db_manager)
        final_input = f"{user_input}\n\n上下文: 正在查询与自定义类别 '{detected_category}' 相关的数据，涉及表: {', '.join(detected_tables)}，其包含以下字段：{', '.join(category_fields)}"

        prompt_template = PromptTemplate.from_template(f"""
                数据库结构:
                {{schema}}
                你是一个专业的Mysql workbench的使用者，现在用户给了你要查询哪些字段，请根据以下需求生成SQL查询:
                输入: {{input}}
                要求:
                1. 使用`反引号`包裹字段名
                3. 只返回可执行的SQL代码，不需要任何其他解释。
                4. 严格使用该自定义类别中的字段，不再使用外键信息进行多表查询。
                5. 在列名称后增加as "comment"，使查询结果中的列名称为对应的中文注释。
                6. 没有指定条件的情况下不要使用where
                6. 使用where时，在where条件中对非数值信息的匹配采用LIKE关键字进行模糊匹配。
                """)

        llm = configure_llm()
        chain = prompt_template | llm | StrOutputParser()
        raw_sql = chain.invoke({"schema": table_info, "input": final_input})
        clean_sql = sql_clean.clean_generated_sql(raw_sql)
        escaped_sql = clean_sql.replace("%", "%%")
        print(f"Generated SQL: {escaped_sql}")

        data, err_msg = execute_query(escaped_sql)
        if err_msg:
            return {"sql": clean_sql, "error": f"查询执行失败: {err_msg}"}

        df = pd.DataFrame(data) if data else pd.DataFrame()
        return {"sql": clean_sql, "df": df}

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": f"处理请求时发生意外错误: {str(e)}"}


# ==============================================================================
#  3. 侧边栏和管理界面的渲染函数
# ==============================================================================
def render_custom_field_content():
    """根据选中的功能渲染内容（确保每次刷新都执行）"""
    selected_func = st.session_state.get('selected_custom_function')
    from components.custom_field_sideBar import render_query_function, render_add_function, render_edit_delete_function
    if selected_func == "新增自定义字段":
        render_add_function()
    elif selected_func == "查询自定义字段":
        render_query_function()
    elif selected_func == "修改自定义字段":
        render_edit_delete_function()


def show_sidebar():
    """显示侧边栏"""
    st.sidebar.markdown("<h2 style='font-size: 18px; margin-bottom: 10px;'>自定义字段管理</h2>", unsafe_allow_html=True)
    if 'selected_custom_function' not in st.session_state:
        st.session_state.selected_custom_function = None

    if st.sidebar.button("新增自定义字段", key="custom_btn_add", use_container_width=True,
                         type="primary" if st.session_state.get(
                             'selected_custom_function') == "新增自定义字段" else "secondary"):
        st.session_state.selected_custom_function = "新增自定义字段"
        st.rerun()

    if st.sidebar.button("查询自定义字段", key="custom_btn_query", use_container_width=True,
                         type="primary" if st.session_state.get(
                             'selected_custom_function') == "查询自定义字段" else "secondary"):
        st.session_state.selected_custom_function = "查询自定义字段"
        st.rerun()

    if st.sidebar.button("修改自定义字段", key="custom_btn_edit", use_container_width=True,
                         type="primary" if st.session_state.get(
                             'selected_custom_function') == "修改自定义字段" else "secondary"):
        st.session_state.selected_custom_function = "修改自定义字段"
        st.rerun()  # 确保点击后能立刻切换视图


# ==============================================================================
#  4. 实现聊天界面和历史记录
# ==============================================================================
def main():
    """主界面"""
    show_sidebar()
    selected_func = st.session_state.get("selected_custom_function")

    if selected_func is None:
        # --- A. 渲染智能查询聊天界面 ---

        # 初始化本页面的聊天记录
        if "custom_chat_messages" not in st.session_state:
            st.session_state.custom_chat_messages = []

        # 显示所有历史消息
        for idx, message in enumerate(st.session_state.custom_chat_messages):

            # --- ！！！新增：根据角色选择要使用的头像！！！ ---
            if message["role"] == "user":
                avatar_to_use = USER_AVATAR
            else:
                avatar_to_use = BOT_AVATAR

            with st.chat_message(message["role"], avatar=avatar_to_use):
                # 显示用户消息
                if message["role"] == "user":
                    st.markdown(message["content"])

                # 显示助手消息
                elif message["role"] == "assistant":
                    if "error" in message and message["error"]:
                        st.error(message["error"])

                    if "df" in message and not message["df"].empty:
                        st.markdown("#### 查询结果:")
                        st.dataframe(message["df"], use_container_width=True)

                        excel_buffer = generate_excel_file(message["df"])
                        st.download_button(
                            label="下载查询结果",
                            data=excel_buffer.getvalue(),
                            file_name=f"custom_query_result_{idx}.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            key=f"custom_download_{idx}"
                        )

        # --- B. 处理新输入 ---
        if user_input := st.chat_input("请输入您的查询需求...", key="custom_field_chat_input"):
            # 1. 显示用户消息 (使用 avatar)
            st.chat_message("user", avatar=USER_AVATAR).markdown(user_input)

            # 2. 将用户消息存入 session
            st.session_state.custom_chat_messages.append({"role": "user", "content": user_input})

            # 3. 立即创建一个 "助手" 聊天框 (带 avatar)
            with st.chat_message("assistant", avatar=BOT_AVATAR):
                # 4. 把你的 spinner 逻辑 *整个* 嵌套进来
                with st.spinner("正在思考，请稍后...."):
                    # 5. 调用处理函数并获取结果
                    result_dict = process_query(user_input, db_manager)

            assistant_message = {"role": "assistant", **result_dict}
            st.session_state.custom_chat_messages.append(assistant_message)

            st.rerun()

    else:
        # --- C. 渲染您已有的自定义字段管理界面 ---
        render_custom_field_content()

        if st.button("← 返回查询功能", key="back_to_query"):
            st.session_state.selected_custom_function = None
            st.rerun()


if __name__ == "__main__":
    init_session_state()
    main()

st.markdown(
    """
    <style>
        /* --- 
        * 自定义侧边栏按钮 (st.button) 样式
        * (已替换掉无效的 st.radio CSS)
        --- */

        /* 规则 1: 
         美化 "未选中" 的 st.button 按钮 (type="secondary")
         我们用 [data-testid="stSidebar"] 来确保只修改侧边栏里的按钮
        */
        [data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"] {
           background-color: #ECF5FF !important; /* 非常淡的蓝色背景 */
           color: #409EFF !important; /* 主蓝色文字 */
           border: none !important;
           border-radius: 0.5rem !important;
        }

        /* 规则 2: (这是你最想要的！)
         美化 "已选中" 的 st.button 按钮 (type="primary")
         (把扎眼的红色 替换成蓝底白字)
        */
        [data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] {
           /* 新的选中样式：蓝底白字 */
           background-color: #409EFF !important; /* 主蓝色背景 */
           color: #FFFFFF !important; /* 白色文字 */
           border: none !important;
           border-radius: 0.5rem !important;
        }

        /* 规则 3:
         美化 "非主要" 的 st.button 按钮 (在 *主内容区*)
         (比如 "查看所有记录", "取消", "修改", "删除" 等)
         我们用 [data-testid="stAppViewContainer"] 来选中主内容区
        */
        [data-testid="stAppViewContainer"] div[data-testid="stButton"] > button:not([kind="primary"]) {
           background-color: #ECF5FF !important;
           color: #409EFF !important;
           border: none !important;
           border-radius: 0.5rem !important;
        }

        /* 规则 4: (推荐)
         为这些新按钮添加悬停(hover)效果
        */

        /* 侧边栏 "未选中" 按钮 和 主内容区 "非主要" 按钮 悬停 */
        [data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"]:hover,
        [data-testid="stAppViewContainer"] div[data-testid="stButton"] > button:not([kind="primary"]):hover {
           background-color: #D9ECFF !important; /* 悬停时颜色加深一点 */
           color: #409EFF !important;
        }

        /* 侧边栏 "选中" 按钮 悬停 */
        [data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"]:hover {
           background-color: #337ECC !important; /* 选中的蓝色加深 */
           color: #FFFFFF !important;
        }
    </style>
    """,
    unsafe_allow_html=True
)