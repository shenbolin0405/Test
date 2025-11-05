# appUtils/ragflow_client.py

import requests
import streamlit as st

from typing import List, Dict, Tuple, Optional

class RAGFlowClient:
    def __init__(self, base_url: str, api_key: str, chat_id: str, model_name: str):
        """
        初始化 RAGFlow 客户端。
        """
        if not all([base_url, api_key, chat_id, model_name]):
            raise ValueError("RAGFlowClient 初始化参数不完整。")

        self.base_url = base_url
        self.api_key = api_key
        self.chat_id = chat_id
        self.model_name = model_name
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        self.chat_endpoint = f"{self.base_url}/api/v1/chats_openai/{self.chat_id}/chat/completions"
        print(f"INFO: RAGFlow 客户端已初始化，目标端点: {self.chat_endpoint}")

    def ask_question(self, messages: List[Dict[str, str]]) -> str:

        if not messages: return "错误：消息列表不能为空。"

        request_messages = messages

        payload = {
            "model": self.model_name,
            "messages": request_messages,  # 使用原始消息列表
            "stream": False
        }

        try:
            response = requests.post(self.chat_endpoint, headers=self.headers, json=payload, timeout=180)
            response.raise_for_status()
            response_data = response.json()

            if "choices" in response_data and response_data["choices"]:
                answer = response_data["choices"][0].get("message", {}).get("content")
                if answer:
                    return answer
            return "未能从响应中解析出答案。"
        except Exception as e:
            error_msg = f"调用 RAGFlow 服务时出错: {e}"
            st.error(error_msg)
            return error_msg