"""Generate SQL locally for a new synthetic user; never connect to a database."""
import getpass, re
from argon2 import PasswordHasher
name=input('Test username: ').strip()
if not re.fullmatch(r'[A-Za-z0-9_-]{3,40}', name): raise SystemExit('Use 3–40 letters, digits, underscores or hyphens')
pw=getpass.getpass('New unique test password (12+ characters): ')
if len(pw)<12 or pw!=getpass.getpass('Repeat password: '): raise SystemExit('Password too short or mismatch')
h=PasswordHasher(time_cost=2,memory_cost=19456,parallelism=1).hash(pw)
print("-- Run ONLY against your isolated staging database:")
print("INSERT INTO users (id,username,password_hash) SELECT COALESCE(MAX(n),0)+1, '%s', '%s' FROM (SELECT MAX(id) AS n FROM users UNION ALL SELECT MAX(id) FROM public_retired_users);"%(name,h))
