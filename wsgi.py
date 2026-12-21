import os
import sys
import site
import glob

project_home = os.path.dirname(os.path.abspath(__file__))
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Add the project's virtualenv packages when deployed on PythonAnywhere.
for packages in glob.glob(os.path.join(project_home, ".venv", "lib", "python*", "site-packages")):
    site.addsitedir(packages)

from deploy_app import app as application
