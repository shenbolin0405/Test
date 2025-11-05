import streamlit as st
from streamlit.logger import get_logger
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings

logger = get_logger('Langchain-Chatbot')

from typing import Any, List, Optional, Dict, Union, TYPE_CHECKING
import requests
from langchain_core.language_models import BaseLLM
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.messages import AIMessage
from langchain_core.outputs import LLMResult, Generation
from pydantic import ConfigDict, Field

# 类定义
if TYPE_CHECKING:
    from langchain_core.caches import BaseCache
    from langchain_core.callbacks import Callbacks
    from langchain_core.callbacks.manager import CallbackManager
else:
    BaseCache = object
    Callbacks = object
    AsyncCallbackManager = object
    CallbackManager = object
    set_llm_cache = lambda cache: None
    get_llm_cache = lambda: None
    SecretStr = str

class ChatDeepSeek(BaseLLM):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    api_key: str
    model: str = "deepseek-chat"
    temperature: float = 0.0
    base_url: str = "https://api.deepseek.com/v1"

    # 需要的方法和属性
    cache: Optional[BaseCache] = None
    verbose: bool = Field(default=False)
    callbacks: Callbacks = Field(default=None)
    callback_manager: CallbackManager = Field(default=None)
    tags: Optional[List[str]] = Field(default=None)
    metadata: Optional[Dict[str, Any]] = Field(default=None)

    def _call(
            self,
            prompt: str,
            stop: Optional[List[str]] = None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs: Any,
    ) -> str:
        """处理 StringPromptValue 类型"""
        from langchain_core.prompt_values import StringPromptValue

        # 提取纯文本内容
        if isinstance(prompt, StringPromptValue):
            prompt_text = prompt.text
        else:
            prompt_text = str(prompt)

        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt_text}],
            "temperature": self.temperature
        }
        response = requests.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def _generate(
            self,
            prompts: List[str],
            stop: Optional[List[str]] = None,
            run_manager: Optional[CallbackManagerForLLMRun] = None,
            **kwargs: Any,
    ) -> LLMResult:
        """实现 _generate 方法"""
        generations = []
        for prompt in prompts:
            response = self._call(prompt, stop=stop, run_manager=run_manager, **kwargs)
            generations.append([Generation(text=response)])

        return LLMResult(generations=generations)

    def invoke(self, input: str, config: Optional[Dict] = None, **kwargs) -> AIMessage:
        """直接返回 AIMessage 兼容格式"""
        response = self._call(input, **kwargs)
        return AIMessage(content=response)

    @property
    def _llm_type(self) -> str:
        """返回LLM类型"""
        return "deepseek"

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        """返回用于标识此LLM的参数"""
        return {
            "model": self.model,
            "temperature": self.temperature,
            "base_url": self.base_url
        }

# decorator
def enable_chat_history(func):
    current_page = func.__qualname__
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = current_page
    if st.session_state["current_page"] != current_page:
        try:
            st.cache_resource.clear()
            del st.session_state["current_page"]
            del st.session_state["messages"]
        except:
            pass

    # 显示聊天历史
    if "messages" not in st.session_state:
        st.session_state["messages"] = [{"role": "assistant", "content": "How can I help you?"}]
    for msg in st.session_state["messages"]:
        st.chat_message(msg["role"]).write(msg["content"])

    def execute(*args, **kwargs):
        func(*args, **kwargs)

    return execute

def display_msg(msg, author):
    """Method to display message on the UI

    Args:
        msg (str): message to display
        author (str): author of the message -user/assistant
    """
    st.session_state.messages.append({"role": author, "content": msg})
    st.chat_message(author).write(msg)

@st.cache_resource
def configure_llm():
    """配置并缓存LLM实例"""
    if "DEEPSEEK_API_KEY" not in st.secrets:
        st.error("DeepSeek API key missing!")
        st.stop()

    llm = ChatDeepSeek(
        api_key=st.secrets["DEEPSEEK_API_KEY"],
        model="deepseek-chat",
        temperature=0
    )
    return llm

def print_qa(cls, question, answer):
    log_str = "\nUsecase: {}\nQuestion: {}\nAnswer: {}\n" + "------" * 10
    logger.info(log_str.format(cls.__name__, question, answer))

@st.cache_resource
def configure_embedding_model():
    embedding_model = FastEmbedEmbeddings(model_name="BAAI/bge-small-en-v1.5")
    return embedding_model