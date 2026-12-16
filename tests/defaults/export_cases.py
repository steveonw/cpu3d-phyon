"""Print the default-field cases as JSON for reference.mjs."""
import json
from default_cases import SIZE, cameras, cases

print(json.dumps(dict(size=SIZE, cases=cases(), cameras=cameras())))
