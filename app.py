from flask import Flask, request, jsonify, render_template
from web3 import Web3
import hashlib
import json
import os
import traceback
import logging

# ==============================================================================
# CONFIGURATION (FILL THESE VALUES)
# ==============================================================================
GANACHE_URL = "http://127.0.0.1:7545"
CONTRACT_ADDRESS = "0x535EC72736e19E67aE1296a9B26777746CD15b34"
ABI_FILENAME = "contract_abi.json"
# ==============================================================================

app = Flask(__name__)

# Logging Setup
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(message)s'
)

# Blockchain Connection Initialization
w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
app.logger.info(f"Connected to blockchain: {w3.is_connected()}")

if not w3.is_connected():
    app.logger.error(f"❌ Could not connect to Ganache at {GANACHE_URL}")

# Contract Setup
def get_contract():
    try:
        checksum_address = Web3.to_checksum_address(CONTRACT_ADDRESS)
        abi_path = os.path.join(os.path.dirname(__file__), ABI_FILENAME)
        
        with open(abi_path, "r") as f:
            abi = json.load(f)
            
        return w3.eth.contract(address=checksum_address, abi=abi)
    except Exception as e:
        app.logger.error(f"❌ Failed to load contract: {str(e)}")
        return None

contract = get_contract()

# Account Setup
def get_account():
    try:
        accounts = w3.eth.accounts
        if not accounts:
            return None
        return accounts[0]
    except Exception as e:
        app.logger.error(f"❌ Failed to get accounts: {str(e)}")
        return None

account = get_account()

# =========================
# Helper Functions
# =========================
def generate_file_hash(file):
    sha256_hash = hashlib.sha256()
    # Read in 64kb chunks for memory efficiency
    for byte_block in iter(lambda: file.read(65536), b""):
        sha256_hash.update(byte_block)
    file.seek(0)  # reset pointer after reading
    return sha256_hash.hexdigest()

# =========================
# API Routes
# =========================

@app.route('/')
def home():
    return render_template("index.html")

@app.route('/upload', methods=['POST'])
def upload_file():
    app.logger.info("📤 /upload route hit")
    if not contract or not account:
        return jsonify({"success": False, "status": "Error", "message": "Blockchain connection not initialized"}), 500

    try:
        if 'file' not in request.files:
            return jsonify({"success": False, "status": "No file", "message": "Please select a file"}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({"success": False, "status": "No file", "message": "No file selected"}), 400

        file_hash = generate_file_hash(file)
        
        tx = contract.functions.uploadFile(
            str(file.filename),
            str(file_hash)
        ).transact({
            'from': account,
            'gas': 3000000
        })

        receipt = w3.eth.wait_for_transaction_receipt(tx)
        
        return jsonify({
            "success": True,
            "status": "File Registered ✅",
            "message": "The file fingerprint is now secured on the blockchain.",
            "fileName": file.filename,
            "hash": file_hash,
            "tx_hash": receipt.transactionHash.hex()
        }), 200

    except Exception as e:
        app.logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "status": "Registration Failed ⚠️",
            "message": str(e)
        }), 500

@app.route('/verify', methods=['POST'])
def verify_file():
    app.logger.info("🔍 /verify route hit")
    if not contract:
        return jsonify({"success": False, "status": "Error", "message": "Blockchain connection not initialized"}), 500

    try:
        if 'file' not in request.files:
            return jsonify({"success": False, "status": "No file", "message": "Please select a file"}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({"success": False, "status": "No file", "message": "No file selected"}), 400

        file_hash = generate_file_hash(file)
        
        # Call smart contract
        result = contract.functions.verifyFile(file_hash).call()

        if isinstance(result, (list, tuple)) and len(result) >= 3:
            return jsonify({
                "success": True,
                "status": "Verified ✅",
                "message": "This file matches an existing blockchain record.",
                "fileName": result[0],
                "uploader": result[1],
                "timestamp": result[2],
                "hash": file_hash
            }), 200

        return jsonify({
            "success": False,
            "status": "Not Found ❌",
            "message": "No matching fingerprint found on the blockchain.",
            "hash": file_hash
        }), 404

    except Exception as e:
        error_text = str(e)
        if "File not found" in error_text:
            return jsonify({
                "success": False,
                "status": "Not Found ❌",
                "message": "This file has not been registered yet.",
                "hash": generate_file_hash(file) if 'file' in locals() else None
            }), 404
            
        app.logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "status": "Verification Error ⚠️",
            "message": "An unexpected blockchain error occurred."
        }), 500

if __name__ == '__main__':
    app.run(debug=True)
