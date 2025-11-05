import base64
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_OAEP, PKCS1_v1_5
from Crypto.Hash import SHA1
from Crypto import Random

publicKey = 'MFwwDQYJKoZIhvcNAQEBBQADSwAwSAJBAKoR8mX0rGKLqzcWmOzbfj64K8ZIgOdHnzkXSOVOZbFu/TJhZ7rFAN+eaGkl3C4buccQd/EjEsj9ir7ijT7h96MCAwEAAQ=='
privateKey = ("MIIBVAIBADANBgkqhkiG9w0BAQEFAASCAT4wggE6AgEAAkEAqhHyZfSsYourNxaY"
              "7Nt+PrgrxkiA50efORdI5U5lsW79MmFnusUA355oaSXcLhu5xxB38SMSyP2KvuKN"
              "PuH3owIDAQABAkAfoiLyL+Z4lf4Myxk6xUDgLaWGximj20CUf+5BKKnlrK+Ed8gA"
              "kM0HqoTt2UZwA5E2MzS4EI2gjfQhz5X28uqxAiEA3wNFxfrCZlSZHb0gn2zDpWow"
              "cSxQAgiCstxGUoOqlW8CIQDDOerGKH5OmCJ4Z21v+F25WaHYPxCFMvwxpcw99Ecv"
              "DQIgIdhDTIqD2jfYjPTY8Jj3EDGPbH2HHuffvflECt3Ek60CIQCFRlCkHpi7hthh"
              "YhovyloRYsM+IS9h/0BzlEAuO0ktMQIgSPT3aFAgJYwKpqRYKlLDVcflZFCKY7u3"
              "UP8iWi1Qw0Y=")

# === 载入密钥（Base64 -> DER） ===
pub_key = RSA.import_key(base64.b64decode(publicKey))
pri_key = RSA.import_key(base64.b64decode(privateKey))

def rsa_encrypt_oaep(plaintext: bytes) -> str:
    """用公钥 OAEP 加密，返回 Base64 密文"""
    cipher = PKCS1_OAEP.new(pub_key, hashAlgo=SHA1)
    ciphertext = cipher.encrypt(plaintext)
    return base64.b64encode(ciphertext).decode('utf-8')

def rsa_decrypt_oaep(cipher_b64: str) -> bytes:
    """用私钥 OAEP 解密"""
    cipher = PKCS1_OAEP.new(pri_key, hashAlgo=SHA1)
    ciphertext = base64.b64decode(cipher_b64)
    return cipher.decrypt(ciphertext)

def rsa_encrypt_v15(plaintext: bytes) -> str:
    """用公钥 PKCS#1 v1.5 加密，返回 Base64 密文"""
    cipher = PKCS1_v1_5.new(pub_key)
    ciphertext = cipher.encrypt(plaintext)
    return base64.b64encode(ciphertext).decode('utf-8')

def rsa_decrypt_v15(cipher_b64: str) -> bytes:
    """用私钥 PKCS#1 v1.5 解密"""
    cipher = PKCS1_v1_5.new(pri_key)
    ciphertext = base64.b64decode(cipher_b64)
    # v1.5 需要提供一个“哑元”以防解密失败时返回它
    sentinel = Random.get_random_bytes(32)
    plaintext = cipher.decrypt(ciphertext, sentinel)
    if plaintext == sentinel:
        raise ValueError("解密失败（可能密钥不匹配或密文损坏）")
    return plaintext

# ======== 演示 ========
if __name__ == "__main__":
    msg_v15  = "xinghai".encode("utf-8")


    # PKCS#1 v1.5
    ct_v15 = rsa_encrypt_v15(msg_v15)
    pt_v15 = rsa_decrypt_v15(ct_v15).decode("utf-8")
    print("[v1.5] 密文(Base64):", ct_v15)
    print("[v1.5] 解密明文:", pt_v15)
