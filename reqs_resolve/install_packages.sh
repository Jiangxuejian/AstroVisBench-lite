pip install astropy-iers-data==0.2026.9.14.0.56.43
pip install certifi
pip install mpi4py
pip install importlib
grep -Ev '^[[:space:]]*#|^[[:space:]]*$' requirements.txt | xargs -n1 -I{} pip install {} --no-deps
