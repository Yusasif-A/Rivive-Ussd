"""
Rivive Service Layer - Business logic for voice-based banking/telco

This replaces USSD backend logic with modern API calls.
For the hackathon, these are MOCKED - but structured to easily
swap in real bank/telco APIs.

Built with Kiro IDE for Kiroween 2026 🎃
"""

import uuid
from datetime import datetime
from typing import Any


class RiviveService:
    """
    Mock service layer for Rivive.
    
    In production, this would call:
    - Real bank APIs (GTBank, Zenith, UBA)
    - Real telco APIs (MTN, Airtel, Glo)
    - Real biller APIs (IKEDC, DSTV, etc.)
    
    For hackathon: returns simulated responses
    """
    
    def __init__(self):
        # Mock user database
        self._users: dict[str, dict] = {}
        
        # Mock contacts/beneficiaries
        self._contacts: dict[str, list[dict]] = {}
        
        # Mock balances
        self._balances: dict[str, float] = {}
        
        # Mock transactions
        self._transactions: dict[str, list[dict]] = {}
        
        # Mock saved billers
        self._billers: dict[str, list[dict]] = {}
        
        self._init_demo_data()
    
    def _init_demo_data(self):
        """Initialize some demo users and data"""
        demo_user = {
            "userId": "USER-001",
            "phoneNumber": "+2348012345678",
            "firstName": "Chinedu",
            "lastName": "Okonkwo",
            "bank": "GTBank",
            "accountNumber": "0123456789",
            "totalTransactions": 0,
        }
        self._users["+2348012345678"] = demo_user
        self._balances["USER-001"] = 150000.00  # ₦150k
        
        # Demo contacts
        self._contacts["USER-001"] = [
            {
                "name": "Landlord",
                "accountNumber": "0987654321",
                "bank": "GTBank",
            },
            {
                "name": "Brother",
                "accountNumber": "1122334455",
                "bank": "Zenith",
            },
        ]
        
        # Demo billers
        self._billers["USER-001"] = [
            {
                "name": "IKEDC",
                "accountNumber": "1234567890",
                "type": "electricity",
            },
        ]
    
    def get_or_create_user(self, phone_number: str) -> dict:
        """Get user by phone or create new one"""
        if phone_number in self._users:
            return self._users[phone_number]
        
        # Create new user
        user_id = f"USER-{uuid.uuid4().hex[:8].upper()}"
        user = {
            "userId": user_id,
            "phoneNumber": phone_number,
            "firstName": "User",
            "lastName": phone_number[-4:],  # Use last 4 digits as temp name
            "bank": "GTBank",
            "accountNumber": "0000000000",
            "totalTransactions": 0,
            "contacts": [],
            "billers": [],
        }
        self._users[phone_number] = user
        self._balances[user_id] = 50000.00  # Default ₦50k
        return user
    
    def get_contact(self, user_id: str, name: str) -> dict | None:
        """Find a saved contact by name"""
        contacts = self._contacts.get(user_id, [])
        name_lower = name.lower()
        
        for contact in contacts:
            if name_lower in contact["name"].lower():
                return contact
        return None
    
    def save_contact(
        self,
        user_id: str,
        name: str,
        account_number: str,
        bank: str,
    ) -> dict:
        """Save a new beneficiary"""
        if user_id not in self._contacts:
            self._contacts[user_id] = []
        
        contact = {
            "name": name,
            "accountNumber": account_number,
            "bank": bank,
        }
        self._contacts[user_id].append(contact)
        return contact
    
    def get_bank_balance(self, user_id: str) -> float:
        """Get user's bank balance"""
        return self._balances.get(user_id, 0.0)
    
    def get_airtime_balance(self, phone_number: str) -> float:
        """Get airtime balance (mock)"""
        # In reality, this would query the telco API
        return 850.50  # Mock ₦850.50
    
    def transfer_money(
        self,
        user_id: str,
        amount: float,
        recipient: dict,
        caller_number: str,
    ) -> dict[str, Any]:
        """
        Execute a money transfer.
        
        This is MOCKED for the hackathon.
        In production: call real bank API (Flutterwave, Paystack, direct bank API)
        """
        balance = self._balances.get(user_id, 0.0)
        
        if balance < amount:
            return {
                "success": False,
                "error": f"Insufficient funds. You have ₦{balance:,.2f}",
            }
        
        # Deduct from balance
        self._balances[user_id] = balance - amount
        new_balance = self._balances[user_id]
        
        # Record transaction
        reference = f"RVV-{uuid.uuid4().hex[:8].upper()}"
        transaction = {
            "reference": reference,
            "type": "TRANSFER",
            "amount": amount,
            "recipient": recipient["name"],
            "recipientAccount": recipient["accountNumber"],
            "bank": recipient["bank"],
            "timestamp": datetime.now().isoformat(),
            "status": "SUCCESS",
            "description": f"Transfer to {recipient['name']}",
        }
        
        if user_id not in self._transactions:
            self._transactions[user_id] = []
        self._transactions[user_id].insert(0, transaction)
        
        return {
            "success": True,
            "reference": reference,
            "newBalance": new_balance,
        }
    
    def get_data_plans(self, network: str = "MTN") -> list[dict]:
        """Get available data plans for a network"""
        plans = {
            "MTN": [
                {"planId": "MTN-1GB", "name": "1GB", "price": 300, "validity": "1 day"},
                {"planId": "MTN-2GB", "name": "2GB", "price": 500, "validity": "2 days"},
                {"planId": "MTN-5GB", "name": "5GB", "price": 1200, "validity": "7 days"},
                {"planId": "MTN-10GB", "name": "10GB", "price": 2000, "validity": "30 days"},
            ],
            "Airtel": [
                {"planId": "ART-1GB", "name": "1GB", "price": 350, "validity": "1 day"},
                {"planId": "ART-2GB", "name": "2GB", "price": 550, "validity": "3 days"},
                {"planId": "ART-6GB", "name": "6GB", "price": 1500, "validity": "7 days"},
            ],
            "Glo": [
                {"planId": "GLO-1.6GB", "name": "1.6GB", "price": 500, "validity": "1 day"},
                {"planId": "GLO-3.9GB", "name": "3.9GB", "price": 1000, "validity": "2 days"},
            ],
        }
        return plans.get(network, plans["MTN"])
    
    def buy_data(
        self,
        user_id: str,
        plan: dict,
        network: str,
        phone_number: str,
    ) -> dict[str, Any]:
        """
        Purchase mobile data.
        
        MOCKED for hackathon. In production: call telco API
        """
        balance = self._balances.get(user_id, 0.0)
        price = plan["price"]
        
        if balance < price:
            return {
                "success": False,
                "error": f"Insufficient funds. Need ₦{price:,.2f}",
            }
        
        # Deduct from balance
        self._balances[user_id] = balance - price
        
        # Record transaction
        reference = f"DATA-{uuid.uuid4().hex[:6].upper()}"
        transaction = {
            "reference": reference,
            "type": "DATA_PURCHASE",
            "amount": price,
            "timestamp": datetime.now().isoformat(),
            "status": "SUCCESS",
            "description": f"{plan['name']} on {network} for {phone_number}",
        }
        
        if user_id not in self._transactions:
            self._transactions[user_id] = []
        self._transactions[user_id].insert(0, transaction)
        
        return {
            "success": True,
            "reference": reference,
            "plan": plan["name"],
            "network": network,
        }
    
    def pay_bill(
        self,
        user_id: str,
        biller: str,
        amount: float,
        account_number: str,
    ) -> dict[str, Any]:
        """
        Pay utility bill.
        
        MOCKED. In production: integrate with IKEDC, DSTV, etc. APIs
        """
        balance = self._balances.get(user_id, 0.0)
        
        if balance < amount:
            return {
                "success": False,
                "error": f"Insufficient funds. You have ₦{balance:,.2f}",
            }
        
        # Deduct from balance
        self._balances[user_id] = balance - amount
        
        # Record transaction
        reference = f"BILL-{uuid.uuid4().hex[:8].upper()}"
        transaction = {
            "reference": reference,
            "type": "BILL_PAYMENT",
            "amount": amount,
            "biller": biller,
            "account": account_number,
            "timestamp": datetime.now().isoformat(),
            "status": "SUCCESS",
            "description": f"{biller} payment",
        }
        
        if user_id not in self._transactions:
            self._transactions[user_id] = []
        self._transactions[user_id].insert(0, transaction)
        
        return {
            "success": True,
            "reference": reference,
            "biller": biller,
        }
    
    def get_saved_biller(self, user_id: str, biller_name: str) -> dict | None:
        """Get a saved biller by name"""
        billers = self._billers.get(user_id, [])
        name_lower = biller_name.lower()
        
        for biller in billers:
            if name_lower in biller["name"].lower():
                return biller
        return None
    
    def get_transactions(self, user_id: str, limit: int = 5) -> list[dict]:
        """Get recent transactions"""
        transactions = self._transactions.get(user_id, [])
        return transactions[:limit]


# Global instance
rivive_service = RiviveService()
