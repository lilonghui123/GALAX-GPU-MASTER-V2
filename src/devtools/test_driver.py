import sys, json
sys.path.insert(0, ".")
from galax.core import driver
r = driver.check_update()
print(json.dumps(r, ensure_ascii=False, indent=1))
print("cmp 621.01 vs", r["version"], driver.compare("621.01", r["version"]))
print("backup:", driver.make_backup()[0:2])
print("backups:", len(driver.list_backups()))
for row in driver.diagnose():
    print(row)
