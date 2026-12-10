"""Standard salted PBKDF2-HMAC-SHA256 credentials; no custom protocol."""
import hashlib
import hmac
import re
import secrets

ITERATIONS = 600_000
DUMMY_SALT = '00' * 24
DUMMY_HASH = '00' * 32

def username(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z0-9_-]{3,32}',value):
        raise ValueError('Invalid credentials')
    return value

def password_input(value):
    if not isinstance(value,str) or not 12 <= len(value) <= 128:
        raise ValueError('Invalid credentials')
    return value

def create(password):
    password_input(password)
    salt=secrets.token_bytes(24)
    result=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,ITERATIONS,32)
    return {'salt_hex':salt.hex(),'hash_hex':result.hex(),'iterations':ITERATIONS}

def verify(password,record):
    password_input(password)
    actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(record['salt_hex']),record['iterations'],32)
    return hmac.compare_digest(actual.hex(),record['hash_hex'])

async def verify_worker(password,record):
    # Native Web Crypto performs the maintained PBKDF2 implementation.
    from js import crypto,Uint8Array,Object
    from pyodide.ffi import to_js
    password_input(password)
    raw=to_js(password.encode())
    salt=to_js(bytes.fromhex(record['salt_hex']))
    usages=to_js(['deriveBits'])
    algorithm=to_js({'name':'PBKDF2','salt':salt,'iterations':record['iterations'],'hash':'SHA-256'},dict_converter=Object.fromEntries)
    try:
        key=await crypto.subtle.importKey('raw',raw,'PBKDF2',False,usages)
        result=await crypto.subtle.deriveBits(algorithm,key,256)
    except Exception as error:
        # Only fixed diagnostic categories: never print credentials or raw exceptions.
        reason=str(error).lower()
        if 'iteration' in reason and ('100000' in reason or '100,000' in reason):
            print('Password KDF rejected: native 100000-iteration limit')
        elif 'buffer' in reason:
            print('Password KDF rejected: native buffer conversion')
        else:
            print('Password KDF rejected: other native crypto failure')
        raise RuntimeError('Native password verification unavailable') from None
    actual=bytes(Uint8Array.new(result).to_py()).hex()
    return hmac.compare_digest(actual,record['hash_hex'])
