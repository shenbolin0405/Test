import streamlit as st

# 定义隐藏右上角菜单和 "Deploy" 按钮的 CSS

def hide():
    hide_streamlit_style = """
    <style>
    /* 隐藏右上角的 Deploy 按钮 */
    div[data-testid="stToolbar"] {
        visibility: hidden;
        height: 0%;
        position: fixed;
    }
    
    /* 隐藏 Streamlit 菜单 (三条杠) */
    #MainMenu {visibility: hidden;}
    
    /* 隐藏页脚 */
    footer {visibility: hidden;}
    </style>
    """

    # 应用 CSS
    st.markdown(hide_streamlit_style, unsafe_allow_html=True)