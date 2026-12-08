CHAOSCRYPT - Advanced Image Encryption and Security Analysis System
Horus University in Egypt - Faculty of Artificial Intelligence Under the supervision of: Dr. Ali Taqi al-Din Team: Shimaa Tamer Abdullah Mohamed Hussin Abobadr (ID 8241450), Sara Ahmed Mohamed Zalat (ID 8241270)
University cryptography project: an experimental logistic-map image cipher benchmarked against AES-256-GCM, with a dark CustomTkinter GUI, statistical security metrics, performance evaluation, CSV/PDF export and a research-paper draft.
The chaos cipher is a research prototype, not secure for real data (no security proof, affine diffusion, no integrity protection). Use AES-256-GCM for anything real.
Install (Windows, Python 3.11+)
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
Python from python.org includes Tk. On Linux install python3-tk first.
Use
Sidebar pages: Dashboard, Image Encryption, Image Decryption, Key Management, Algorithm Comparison, Histogram Analysis, Security Analysis, Performance Evaluation, Experimental Results, About. Typical flow: Key Management -> generate and save a key (password-protected) -> Image Encryption -> save the .ccenc (chaos) / .ccaes (AES-GCM) file -> Image Decryption with the key. Keys are never saved unless you click a save button. Dashboard numbers come from results/operations.csv.
Reproduce the experiments (headless)
python -m experiments.experiment_runner --sizes 256 512 1024 --kinds texture shapes --trials 5 --fresh
Writes results/experiments.csv, results/environment.json, results/charts/*.png, exports/experiment_results.csv, exports/experiment_report.pdf. Takes about 3 minutes (chaos 1024 px is slow).
Reference implementation for the paper (command line)
The numerical results of the paper (Sections VII and VIII) were produced by a separate command-line reference implementation, not the GUI code.
python kodak_benchmark.py            # Section VII: benchmark against AES-256-GCM
python security_experiments.py       # Section VIII: security experiments
python run_finite_precision.py       # Section VIII-H: compiles and runs finite_precision.c
python -m pytest tests/test_roundtrip.py
Result CSV/JSON files are in results/.
Kodak images
The Kodak images are not redistributed in this repository.
Original source: https://r0k.us/graphics/kodak/ (Kodak Lossless True Color Image Suite, 24 images)
Copy used for the experiments: https://github.com/MohamedBakrAli/Kodak-Lossless-True-Color-Image-Suite, commit dd2e110
Download 01.png to 24.png (referred to as kodim01 to kodim24) and place them in a local folder before running the Kodak benchmark. Their SHA-256 hashes are recorded with the results.
Tests
python -m pytest
89 tests: round trips (RGB/gray/many sizes), wrong keys, tampering, empty/invalid files, key files, metrics, experiment runner, exports, controller, and a GUI smoke test.
Layout
core/ ciphers, keys, image I/O - analysis/ metrics and charts - experiments/ runner, results, dataset - gui/ pages (+ controller.py testable logic) - research/ paper, methodology, references, diagrams - assets/ result charts - dataset/, results/, exports/.
What was and was not verified
Verified (executed): all non-GUI code, the 89 tests, the full benchmark (results in research/research_paper.md). Not verified: the real CustomTkinter window. The build sandbox had no Tk/display and no network, so the GUI was tested only through a stub toolkit that runs every page's logic and button handlers against the real code. Layout, colours, animation, zoom/pan and matplotlib embedding are untested - run python main.py and report problems. No application screenshots are included for that reason (assets/ holds result charts only). Reference entries marked "verify" in research/ must be checked before submission.
