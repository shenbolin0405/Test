import os
import pymysql
import bcrypt
import base64
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from dotenv import load_dotenv

# --- 关键改动：我们使用 PyCryptodome，和 authenticator.py 保持一致 ---
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
from Crypto.Hash import SHA1  # (PyCryptodome 可能会用到，以防万一)

# ---

# ---
load_dotenv()
app = FastAPI()

PUBLIC_KEY_STR = """-----BEGIN PUBLIC KEY-----
MFwwDQYJKoZIhvcNAQEBBQADSwAwSAJBAKoR8mX0rGKLqzcWmOzbfj64K8ZIgOdH
nzkXSOVOZbFu/TJhZ7rFAN+eaGkl3C4buccQd/EjEsj9ir7ijT7h96MCAwEAAQ==
-----END PUBLIC KEY-----"""

PRIVATE_KEY_STR = """-----BEGIN RSA PRIVATE KEY-----
MIIBVAIBADANBgkqhkiG9w0BAQEFAASCAT4wggE6AgEAAkEAqhHyZfSsYourNxaY
7Nt+PrgrxkiA50efORdI5U5lsW79MmFnusUA355oaSXcLhu5xxB38SMSyP2KvuKN
PuH3owIDAQABAkAfoiLyL+Z4lf4Myxk6xUDgLaWGximj20CUf+5BKKnlrK+Ed8gA
kM0HqoTt2UZwA5E2MzS4EI2gjfQhz5X28uqxAiEA3wNFxfrCZlSZHb0gn2zDpWow
cSxQAgiCstxGUoOqlW8CIQDDOerGKH5OmCJ4Z21v+F25WaHYPxCFMvwxpcw99Ecv
DQIgIdhDTIqD2jfYjPTY8Jj3EDGPbH2HHuffvflECt3Ek60CIQCFRlCkHpi7hthh
YhovyloRYsM+IS9h/0BzlEAuO0ktMQIgSPT3aFAgJYwKpqRYKlLDVcflZFCKY7u3
UP8iWi1Qw0Y=
-----END RSA PRIVATE KEY-----"""

try:
    # 使用 PyCryptodome 加载密钥
    private_key_obj = RSA.import_key(PRIVATE_KEY_STR)
    # 创建一个用于解密的 cipher 对象 (PKCS#1 v1.5 方案)
    PKCS1_V1_5_CIPHER = PKCS1_v1_5.new(private_key_obj)
    print("✅ PyCryptodome 密钥加载成功！服务准备就绪。")

except Exception as e:
    print(f"❌ 致命错误：硬编码的密钥字符串有误: {e}")
    # 如果这里报错，说明我们复制粘贴错了，但绝不会是 'extra data'
    raise e

# ---
# 3. 数据库配置
# ---
DB_CONFIG = {
    'host': os.getenv("DB_HOST"),
    'port': int(os.getenv("DB_PORT", 3306)),
    'user': os.getenv("DB_USER"),
    'password': os.getenv("DB_PASSWORD"),
    'db': os.getenv("DB_NAME"),
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}


def get_db_connection():
    try:
        db_config_with_ssl = DB_CONFIG.copy()
        db_config_with_ssl['ssl'] = False  # 明确禁用SSL
        conn = pymysql.connect(**db_config_with_ssl)
        return conn
    except pymysql.MySQLError as e:
        print(f"数据库连接失败: {e}")
        return None


# ---
# 4. API 端点
# ---

# Pydantic 模型
class EncryptedUserCredentials(BaseModel):
    username: str
    password: str


# 公钥端点
@app.get("/auth/public-key")
def get_public_key():
    """向前端提供硬编码的公钥。"""
    return {"publicKey": PUBLIC_KEY_STR}


# 根路径
@app.get("/")
def read_root():
    return {"message": "RuoYi-Python 桥接服务 [PyCryptodome版] 正在运行"}


# 登录端点
@app.post("/login")
async def verify_login(credentials: EncryptedUserCredentials):
    """
    使用 PyCryptodome (PKCS#1 v1.5) 解密并验证登录。
    """

    # ---解密 ---
    try:
        encrypted_password_bytes = base64.b64decode(credentials.password)

        # PyCryptodome 需要一个“哨兵”对象来捕获解密失败
        sentinel = b'DECRYPTION_FAILED'

        decrypted_password_bytes = PKCS1_V1_5_CIPHER.decrypt(encrypted_password_bytes, sentinel)

        if decrypted_password_bytes == sentinel:
            raise ValueError("解密失败（密文或密钥不匹配）")

        decrypted_password = decrypted_password_bytes.decode('utf-8')

    except Exception as e:
        print(f"使用 PKCS1v15 (PyCryptodome) 解密密码失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效的凭证格式: {e}"
        )

    # --- 数据库验证---
    conn = get_db_connection()
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="数据库服务暂时不可用。"
        )

    try:
        with conn.cursor() as cursor:
            sql = """
                  SELECT u.user_id, \
                         u.user_name, \
                         u.password, \
                         u.status, \
                         r.role_key AS role
                  FROM sys_user u
                           LEFT JOIN sys_user_role ur ON u.user_id = ur.user_id
                           LEFT JOIN sys_role r ON ur.role_id = r.role_id
                  WHERE u.user_name = %s \
                  """
            cursor.execute(sql, (credentials.username,))
            user = cursor.fetchone()

            if not user or user['status'] == '1':
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="用户名或密码不正确"
                )

            is_password_correct = bcrypt.checkpw(
                decrypted_password.encode('utf-8'),
                user['password'].encode('utf-8')
            )

            if not is_password_correct:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="用户名或密码不正确"
                )

            return {
                "success": True,
                "username": user['user_name'],
                "user_id": user['user_id'],
                "role": user['role']
            }

    finally:
        if conn:
            conn.close()