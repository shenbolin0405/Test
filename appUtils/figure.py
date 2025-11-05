import pandas as pd
import streamlit as st
import plotly.express as px

def create_figure_from_vanna(vn, question: str, sql: str, df: pd.DataFrame) -> any:
    """
    一个独立的辅助函数，封装了从判断到生成图表的完整流程。

    Args:
        vn: 您的 Vanna 实例
        question, sql, df: 相关上下文

    Returns:
        一个 Plotly Figure 对象，或者 None
    """

    print("Vanna INFO: 正在生成绘图代码...")
    plotly_code = vn.generate_plotly_code(question=question, sql=sql, df=df)

    # 3. 如果成功生成代码，就安全地执行它
    if plotly_code:
        print("Vanna INFO: 正在执行绘图代码...")
        try:
            local_scope = {'df': df, 'px': px}
            exec(plotly_code, globals(), local_scope)
            fig = local_scope.get('fig')

            if fig:
                print("Vanna INFO: 图表对象已成功创建。")
                return fig
            else:
                print("Vanna WARNING: 绘图代码已执行，但未找到 'fig' 对象。")
                return None
        except Exception as e:
            print(f"Vanna ERROR: 执行绘图代码时出错: {e}")
            st.warning("图表代码已生成，但在执行时出错，无法显示图表。")
            return None
    else:
        print("Vanna WARNING: 未能成功生成绘图代码。")
        return None