import bcrypt
import sys

# --- 在这里输入一个你记得住的新密码 ---
new_password = "123456"

# --- 检查密码 ---
if not new_password:
    print("错误：请在 new_password 变量中设置一个密码。")
    sys.exit()

print(f"正在为明文密码 '{new_password}' 生成 Bcrypt 哈希...")

# --- 生成哈希 ---
try:
    hashed_bytes = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
    hashed_password_str = hashed_bytes.decode('utf-8')

    print("\n✅ 哈希生成成功！")
    print("--- 请复制下面这行完整的哈希值 ---")
    print(hashed_password_str)
    print("---------------------------------")

except Exception as e:
    print(f"\n❌ 错误: {e}")