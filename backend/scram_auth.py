"""SCRAM-SHA-256 using Scramp. Password KDF never runs in request handlers."""
import hashlib
import hmac
import re
import secrets
from scramp import ScramMechanism
from passwords import ITERATIONS,password_input,username

MECHANISM=ScramMechanism('SCRAM-SHA-256')

def create_scram(password):
    password_input(password)
    if not password.isascii():raise ValueError('Administrative passwords must be printable ASCII')
    salt,stored,server,iterations=MECHANISM.make_auth_info(password,iteration_count=ITERATIONS,salt=secrets.token_bytes(24))
    return {'salt_hex':salt.hex(),'stored_key_hex':stored.hex(),'server_key_hex':server.hex(),'iterations':iterations}

def first_username(message):
    if not isinstance(message,str) or len(message)>250:raise ValueError('Invalid credentials')
    match=re.fullmatch(r'n,,n=([a-z0-9_-]{3,32}),r=([A-Za-z0-9+/=._-]{16,128})',message)
    if not match:raise ValueError('Invalid credentials')
    return username(match.group(1))

def auth_info(record,name,seed):
    if record:return bytes.fromhex(record['salt_hex']),bytes.fromhex(record['stored_key_hex']),bytes.fromhex(record['server_key_hex']),record['iterations']
    # Stable, secret-keyed fake records prevent username enumeration by salt changes.
    key=seed.encode();u=name.encode()
    return (hmac.digest(key,b'salt:'+u,'sha256')[:24],hmac.digest(key,b'stored:'+u,'sha256'),hmac.digest(key,b'server:'+u,'sha256'),ITERATIONS)

def server(record,name,seed,nonce,client_first):
    if first_username(client_first)!=name:raise ValueError('Invalid credentials')
    value=auth_info(record,name,seed)
    s=MECHANISM.make_server(lambda requested:value if requested==name else None,s_nonce=nonce)
    s.set_client_first(client_first)
    return s

def finish(record,challenge,seed,message):
    if not isinstance(message,str) or len(message)>1024:raise ValueError('Invalid credentials')
    s=server(record,challenge['username'],seed,challenge['server_nonce'],challenge['client_first'])
    s.get_server_first();s.set_client_final(message)
    if not record or record['version']!=challenge['credential_version']:raise ValueError('Invalid credentials')
    return s.get_server_final()
