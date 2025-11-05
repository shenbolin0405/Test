# pages/4_知识库管理.py
import subprocess
import sys

import streamlit as st
import time

from components.page_head import render_page_header
from css import hide
from shared_vanna import get_vanna
from userLogin import authenticator

# 隐藏右上角streamlit标识
hide()

# 首先，调用页面守卫，确保用户已经登录
authenticator.page_guard()

# --- 共享Vanna实例 ---
vn, _ = get_vanna()
MYSQL_DATABASE = st.secrets.get("MYSQL_DATABASE")

# 然后，检查用户的角色是否为 'admin'
if st.session_state.get('user_role') != 'admin':
    st.error("🚫 访问被拒绝！")
    st.warning("此页面仅限管理员访问。")
    # 如果不是管理员，立即停止页面执行
    st.stop()


# --- 页面基础内容 ---
st.set_page_config(layout="wide", page_title="术语管理")
# === 隐藏app ---
render_page_header("术语管理")
# --- 数据库表结构管理 ---
st.info("ℹ️ 当您在数据库中新增了表、修改了表结构或字段注释后，请点击下方的按钮来更新AI的知识库。")
if st.button("🔄 刷新表结构知识库", ...):
    st.warning(
        "警告：此操作会停止当前应用服务，在后台重建知识库，然后需要您手动刷新浏览器页面。请确认没有其他用户正在使用！")

    if st.button("我确认，继续刷新"):
        with st.spinner("正在后台执行刷新脚本..."):
            try:

                python_executable = sys.executable  # 获取当前 python 解释器的路径
                script_path = "build_detailed_schema_kb.py"  # 确保这个脚本在根目录

                # 运行脚本并捕获输出
                result = subprocess.run(
                    [python_executable, script_path],
                    capture_output=True,
                    text=True,
                    check=True  # 如果脚本报错，这里会抛出异常
                )

                # 在 expander 中显示脚本的输出日志
                with st.expander("后台刷新日志", expanded=True):
                    st.code(result.stdout)
                    if result.stderr:
                        st.error(result.stderr)

                st.success("后台刷新成功！现在您可以刷新浏览器页面来加载新的知识库。")
                st.info("提示：您可能需要按 Ctrl+F5 或 Shift+F5 进行强制刷新。")

            except FileNotFoundError:
                st.error(f"错误：无法找到刷新脚本 '{script_path}'。请确保它位于项目根目录。")
            except subprocess.CalledProcessError as e:
                st.error("后台刷新脚本执行失败！")
                with st.expander("错误日志", expanded=True):
                    st.code(e.stdout)
                    st.error(e.stderr)

# --- 业务知识与范例管理 ---
st.subheader("️业务知识与范例管理")
tab1, tab2 = st.tabs(["业务术语", "SQL查询范例"])

# --- Tab 1: 业务术语管理 ---
with tab1:
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 添加新术语")

        # 1. 创建一个普通的输入框，不使用 key
        new_doc = st.text_area(
            "输入业务术语的定义:",
            placeholder="例如: '用户通常会用‘局站’、‘机房’来指代设备所在的物理位置，这对应locations表中的信息。'",
            height=280
        )

        # 2. 按钮只负责处理当前 new_doc 变量的值
        if st.button("添加业务术语"):
            if new_doc:
                vn.add_documentation(documentation=new_doc)
                st.success("术语添加成功！")
                time.sleep(1)
                st.rerun()  # 刷新页面以在右侧看到更新
            else:
                st.warning("请输入内容。")

    with col2:
        st.markdown("#### 查看/删除现有术语")
        training_data = vn.get_training_data()
        docs = training_data[training_data['training_data_type'] == 'documentation']

        if docs.empty:
            st.info("当前没有已定义的业务术语。")
        else:
            with st.container(height=300):
                for index, row in docs.iterrows():
                    doc_id = row['id']
                    doc_content = row.get('content', '无效的内容')
                    # 我们为每一个删除按钮都提供一个唯一的 key
                    if st.button(f"❌ 删除: {doc_content}", key=f"del_doc_{doc_id}"):
                        vn.remove_training_data(id=doc_id)
                        st.success("已删除。")
                        time.sleep(1)
                        st.rerun()

# --- Tab 2: SQL范例管理 ---
with tab2:
    col3, col4 = st.columns(2)
    with col3:
        st.markdown("#### 添加新范例")

        # 1. 创建普通的输入框，不使用 key
        new_sql_question = st.text_area(
            "输入一个自然语言问题:",
            placeholder="例如: '找出存款最多的前3位客户是谁？'"
        )
        new_sql_query = st.text_area(
            "输入与之对应的、正确的SQL查询:",
            placeholder="SELECT c.name, a.balance FROM ...",
            height=200
        )

        # 2. 按钮只负责处理当前变量的值
        if st.button("添加SQL范例"):
            if new_sql_question and new_sql_query:
                vn.add_question_sql(question=new_sql_question, sql=new_sql_query)
                st.success("SQL范例添加成功！")
                time.sleep(1)
                st.rerun() # 刷新页面以在右侧看到更新
            else:
                st.warning("问题和SQL都不能为空。")

    # --- 这是被补全的“查看/删除现有范例”逻辑 ---
    with col4:
        st.markdown("#### 查看/删除现有范例")
        training_data = vn.get_training_data()
        sqls = training_data[training_data['training_data_type'] == 'sql']

        if sqls.empty:
            st.info("当前没有已添加的SQL范例。")
        else:
            # 使用 st.container 创建一个带滚动条的区域，防止列表过长
            with st.container(height=380):
                for index, row in sqls.iterrows():
                    sql_id = row['id']
                    sql_question = row.get('question', '无效的问题')
                    sql_query = row.get('content', '无效的SQL')

                    with st.expander(f"❓ {sql_question}"):
                        st.code(sql_query, language="sql")
                        if st.button("❌ 删除此范例", key=f"del_sql_{sql_id}"):
                            vn.remove_training_data(id=sql_id)
                            st.success("已删除。")
                            time.sleep(1)
                            st.rerun()