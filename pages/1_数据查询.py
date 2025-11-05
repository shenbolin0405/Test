from _datetime import datetime
import os
from appUtils.excel_util import generate_excel_file
from components.history_siderBar import render_history_sidebar
from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

os.environ["TOKENIZERS_PARALLELISM"] = "false"
import streamlit as st
from appUtils.translate import translate_dataframe_columns
from appUtils.history_manager import HistoryManager
from shared_vanna import get_vanna

USER_AVATAR = "images/user_icon.png"
BOT_AVATAR = "images/bot_icon.png"

# 隐藏右上角streamlit标识
hide()

authenticator.page_guard()


# --- 页面基础配置 ---
st.set_page_config(layout="wide", page_title="数据智能查询平台",initial_sidebar_state="expanded")

render_page_header("智能数据查询")


# --- 历史记录设置 ---
history_mgr = HistoryManager()

if 'query_history' not in st.session_state:
    current_username = st.session_state.get("username")
    if current_username:
        # 确保 user_id 也被初始化
        if 'user_id' not in st.session_state:
            st.session_state.user_id = history_mgr.get_user_id_by_username(current_username)

        # 从数据库加载历史记录
        print("INFO: Session 中未找到 query_history，正在从数据库加载...")
        st.session_state.query_history = history_mgr.get_history_by_user_id(st.session_state.user_id)
    else:
        # 如果连用户名都没有（理论上 page_guard 会阻止这种情况），则初始化为空
        print("INFO: 用户未登录，初始化空的 query_history。")
        st.session_state.user_id = 0
        st.session_state.query_history = []


# --- Vanna 后端设置 ---
with st.spinner("正在初始化AI模型和数据连接，请稍候..."):
    vn, column_map = get_vanna()





# --- 渲染侧边栏的历史记录 ---
user_history = history_mgr.get_history_by_user_id(st.session_state.user_id)
render_history_sidebar(user_history)

# --- 主聊天界面 ---
if "messages" not in st.session_state:
    st.session_state.messages = []

for idx, message in enumerate(st.session_state.messages):

    # --- 根据角色选择要使用的头像 ---
    if message["role"] == "user":
        avatar_to_use = USER_AVATAR
    else:
        avatar_to_use = BOT_AVATAR

    # --- 在 st.chat_message 中使用 avatar 参数 ---
    with st.chat_message(message["role"], avatar=avatar_to_use):

        # A. 显示用户消息
        if message["role"] == "user":
            st.markdown(message["content"])

        # B. 显示助手消息和反馈按钮
        if message["role"] == "assistant":
            # 显示 DataFrame, 图表等

            if message.get("df") is not None and not message["df"].empty:
                st.markdown("#### 查询结果:")
                df_translated = translate_dataframe_columns(message["content"], message["df"], column_map)

                st.dataframe(df_translated, use_container_width=True)

                # 检查消息中是否存了 plotly_code
                plotly_code = message.get("plotly_code")
                if plotly_code:
                    st.markdown("#### 生成图表:")
                    try:
                        fig = vn.get_plotly_figure(plotly_code=plotly_code, df=message["df"])
                        # 3. 显示图表
                        st.plotly_chart(fig, use_container_width=True)
                    except Exception as plot_e:
                        st.warning(f"绘制图表时出错: {plot_e}")

                # C. 在这里渲染和处理反馈按钮
                # 增加一个'feedback_given'状态，避免重复反馈
                if not message.get("feedback_given"):
                    col1, col2, _ = st.columns([1, 1, 5])

                    history_id = message.get("history_id")

                    # “有帮助”按钮
                    if col1.button("👍 有帮助", key=f"helpful_{idx}"):
                        # 从消息历史中安全地获取问题和SQL
                        history_mgr.update_feedback(history_id=history_id, is_helpful=1)
                        # 用户问题是当前助手消息的前一条消息
                        if idx > 0 and st.session_state.messages[idx - 1]["role"] == "user":
                            question_for_training = st.session_state.messages[idx - 1]["content"]
                            sql_for_training = message["content"]

                            vn.train(question=question_for_training, sql=sql_for_training)
                            st.success("感谢您的反馈，这个问答已被添加到知识库！")

                            # 标记为已反馈
                            st.session_state.messages[idx]["feedback_given"] = True
                            st.rerun()  # 立即重跑以隐藏按钮
                        else:
                            st.warning("无法找到对应的原始问题进行学习。")

                    # “无帮助”按钮
                    if col2.button("👎 无帮助", key=f"unhelpful_{idx}"):
                        history_mgr.update_feedback(history_id=history_id, is_helpful=0)
                        st.info("感谢您的反馈！")
                        # 标记为已反馈
                        st.session_state.messages[idx]["feedback_given"] = True
                        st.rerun()

                excel_buffer = generate_excel_file(df_translated)
                st.download_button(
                    label="下载查询结果",
                    data=excel_buffer.getvalue(),
                    file_name=f"查询结果_{idx}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"download_{idx}"
                )

if question := st.chat_input("例如: '查询某个基站有多少设备'"):
    # 1. 显示用户消息 (假设你已经定义了 USER_AVATAR 和 BOT_AVATAR)
    st.chat_message("user", avatar=USER_AVATAR).markdown(question)

    # 2. 将用户消息存入历史
    st.session_state.messages.append({"role": "user", "content": question})

    # 3. 立即创建一个 "助手" 聊天框
    with st.chat_message("assistant", avatar=BOT_AVATAR):

        with st.spinner('正在思考，请稍候...'):

            try:
                sql = vn.generate_sql(question=question)
                df = vn.run_sql(sql=sql) if sql else None

                plotly_code = None
                CHART_KEYWORDS = ["图", "图表", "画图", "绘制", "chart", "plot", "graph", "visualize"]

                # 2. 检查用户的提问 (question) 是否包含任何关键词
                question_lower = question.lower()
                should_generate_chart = any(keyword in question_lower for keyword in CHART_KEYWORDS)

                # 3. 如果检测到关键词，并且有数据，则尝试生成图表
                if should_generate_chart and df is not None and not df.empty:
                    try:
                        st.info("检测到图表请求，正在为您生成图表...")  # 友好提示
                        plotly_code = vn.generate_plotly_code(question=question, sql=sql, df=df)
                    except Exception as plot_e:
                        st.warning(f"生成图表代码时出错: {plot_e}")

                new_history_id = None
                if sql:
                    insert_result = history_mgr.add_history_record(
                        user_id=st.session_state.user_id,
                        history_content=question,
                        sql_template=sql
                    )
                    if insert_result["success"]:
                        new_history_id = insert_result.get("id")
                        new_record = {
                            "question": question,
                            "sql": sql,
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                        st.session_state.query_history.insert(0, new_record)

            except Exception as e:
                # 如果 Vanna 失败了, 显示错误并停止
                st.error(f"处理请求时出错: {e}")
                assistant_message = {
                    "role": "assistant",
                    "content": f"处理请求时出错: {e}",
                    "df": None,
                    "plotly_code": None,
                    "history_id": None,
                    "feedback_given": True  # 错误消息不需要反馈
                }
                st.session_state.messages.append(assistant_message)
                st.rerun()
                st.stop()  # 停止执行，防止后续代码出错

    assistant_message = {
        "role": "assistant",
        "content": sql,
        "df": df,
        "plotly_code": plotly_code,  # (确保你已修复这里)
        "history_id": new_history_id,  # (确保你已修复这里)
        "feedback_given": False
    }
    st.session_state.messages.append(assistant_message)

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

