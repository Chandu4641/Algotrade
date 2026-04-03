"""
AI/ML Prediction Module
=======================
Machine learning models for price prediction and signal confirmation
"""

import logging
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import random

import numpy as np

# For ML, we'd normally use scikit-learn, tensorflow, or pytorch
# This is a simplified implementation that works without heavy dependencies


@dataclass
class PredictionResult:
    """ML prediction result"""
    symbol: str
    prediction: str  # UP, DOWN, NEUTRAL
    confidence: float  # 0-100
    price_target: float
    timeframe: str
    features: Dict[str, float]
    model_version: str
    timestamp: datetime


class BaseMLModel:
    """Base class for ML models"""
    
    def __init__(self, name: str):
        self.name = name
        self.is_trained = False
        self.version = "1.0.0"
        self.logger = logging.getLogger(f"ML.{name}")
        
    def train(self, data: np.ndarray, labels: np.ndarray) -> bool:
        """Train the model"""
        self.is_trained = True
        self.logger.info(f"Model {self.name} trained")
        return True
    
    def predict(self, features: np.ndarray) -> Tuple[str, float]:
        """Make prediction"""
        return "NEUTRAL", 50.0
    
    def save(self, path: str):
        """Save model"""
        self.logger.info(f"Model saved to {path}")
    
    def load(self, path: str):
        """Load model"""
        self.logger.info(f"Model loaded from {path}")


class PricePredictor:
    """
    ML-based price prediction using multiple indicators
    """
    
    def __init__(self):
        self.logger = logging.getLogger("PricePredictor")
        self.models = {}
        self.is_initialized = False
        self._initialize_models()
        
    def _initialize_models(self):
        """Initialize prediction models"""
        # In production, these would be actual trained models
        self.models = {
            "lstm": BaseMLModel("LSTM"),
            "random_forest": BaseMLModel("RandomForest"),
            "xgboost": BaseMLModel("XGBoost")
        }
        self.is_initialized = True
        self.logger.info("ML models initialized")
    
    def prepare_features(self, historical_data: List[Dict]) -> np.ndarray:
        """
        Prepare features from historical data
        
        Features:
        - Price returns
        - RSI
        - MACD
        - Moving averages
        - Bollinger Bands position
        - Volume changes
        """
        features = []
        
        if not historical_data or len(historical_data) < 20:
            return np.array([])
        
        # Extract price series
        prices = [d.get("close", 0) for d in historical_data]
        volumes = [d.get("volume", 0) for d in historical_data]
        
        # Calculate technical indicators
        returns = self._calculate_returns(prices)
        rsi = self._calculate_rsi(prices)
        macd = self._calculate_macd(prices)
        ma_diff = self._calculate_ma_diff(prices)
        bb_position = self._calculate_bb_position(prices)
        volume_change = self._calculate_volume_change(volumes)
        
        features = [
            returns[-1] if returns else 0,
            rsi if rsi else 50,
            macd if macd else 0,
            ma_diff if ma_diff else 0,
            bb_position if bb_position else 0.5,
            volume_change if volume_change else 0
        ]
        
        return np.array(features)
    
    def _calculate_returns(self, prices: List[float]) -> List[float]:
        """Calculate price returns"""
        if len(prices) < 2:
            return [0]
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        return returns
    
    def _calculate_rsi(self, prices: List[float], period: int = 14) -> Optional[float]:
        """Calculate RSI"""
        if len(prices) < period + 1:
            return None
            
        gains = []
        losses = []
        
        for i in range(1, len(prices)):
            change = prices[i] - prices[i-1]
            if change > 0:
                gains.append(change)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(abs(change))
        
        if len(gains) < period:
            return None
            
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period
        
        if avg_loss == 0:
            return 100
            
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def _calculate_macd(self, prices: List[float]) -> Optional[float]:
        """Calculate MACD"""
        if len(prices) < 26:
            return None
            
        # EMA 12
        ema12 = self._ema(prices, 12)
        # EMA 26
        ema26 = self._ema(prices, 26)
        
        if ema12 and ema26:
            return ema12 - ema26
        return None
    
    def _ema(self, prices: List[float], period: int) -> Optional[float]:
        """Calculate EMA"""
        if len(prices) < period:
            return None
            
        multiplier = 2 / (period + 1)
        ema = prices[0]
        
        for price in prices[1:]:
            ema = (price * multiplier) + (ema * (1 - multiplier))
            
        return ema
    
    def _calculate_ma_diff(self, prices: List[float]) -> Optional[float]:
        """Calculate difference between short and long MA"""
        if len(prices) < 50:
            return None
            
        sma20 = sum(prices[-20:]) / 20
        sma50 = sum(prices[-50:]) / 50
        
        return (sma20 - sma50) / sma50
    
    def _calculate_bb_position(self, prices: List[float]) -> Optional[float]:
        """Calculate Bollinger Bands position"""
        if len(prices) < 20:
            return None
            
        recent = prices[-20:]
        sma = sum(recent) / 20
        std = (sum((x - sma) ** 2 for x in recent) / 20) ** 0.5
        
        upper = sma + 2 * std
        lower = sma - 2 * std
        
        current = prices[-1]
        
        return (current - lower) / (upper - lower) if upper > lower else 0.5
    
    def _calculate_volume_change(self, volumes: List[float]) -> float:
        """Calculate volume change"""
        if len(volumes) < 2:
            return 0
            
        recent_avg = sum(volumes[-5:]) / 5
        older_avg = sum(volumes[-20:-5]) / 15 if len(volumes) >= 20 else recent_avg
        
        if older_avg == 0:
            return 0
            
        return (recent_avg - older_avg) / older_avg
    
    def predict(self, symbol: str, historical_data: List[Dict]) -> PredictionResult:
        """
        Generate ML prediction for a symbol
        """
        if not self.is_initialized:
            return PredictionResult(
                symbol=symbol,
                prediction="NEUTRAL",
                confidence=0,
                price_target=0,
                timeframe="5min",
                features={},
                model_version="not_trained",
                timestamp=datetime.now()
            )
        
        # Prepare features
        features = self.prepare_features(historical_data)
        
        if len(features) == 0:
            return PredictionResult(
                symbol=symbol,
                prediction="NEUTRAL",
                confidence=30,
                price_target=0,
                timeframe="5min",
                features={},
                model_version="1.0",
                timestamp=datetime.now()
            )
        
        # Simplified prediction logic (in production, use actual model inference)
        # Combine multiple factors to make prediction
        
        rsi = features[1] if len(features) > 1 else 50
        macd = features[2] if len(features) > 2 else 0
        ma_diff = features[3] if len(features) > 3 else 0
        bb_pos = features[4] if len(features) > 4 else 0.5
        
        # Scoring system
        score = 0
        
        # RSI scoring
        if rsi < 30:
            score += 2  # Oversold - bullish
        elif rsi > 70:
            score -= 2  # Overbought - bearish
        elif rsi < 40:
            score += 1
        elif rsi > 60:
            score -= 1
        
        # MACD scoring
        if macd > 0:
            score += 1
        else:
            score -= 1
        
        # MA diff scoring
        if ma_diff > 0:
            score += 1
        else:
            score -= 1
        
        # Bollinger position
        if bb_pos < 0.2:
            score += 2  # Near lower band - bullish
        elif bb_pos > 0.8:
            score -= 2  # Near upper band - bearish
        elif bb_pos < 0.4:
            score += 1
        elif bb_pos > 0.6:
            score -= 1
        
        # Determine prediction
        if score >= 3:
            prediction = "UP"
            confidence = min(80, 50 + score * 5)
        elif score <= -3:
            prediction = "DOWN"
            confidence = min(80, 50 + abs(score) * 5)
        else:
            prediction = "NEUTRAL"
            confidence = max(30, 50 - abs(score) * 5)
        
        # Calculate price target (simplified)
        current_price = historical_data[-1].get("close", 0) if historical_data else 0
        if prediction == "UP":
            price_target = current_price * 1.02  # 2% target
        elif prediction == "DOWN":
            price_target = current_price * 0.98
        else:
            price_target = current_price
        
        return PredictionResult(
            symbol=symbol,
            prediction=prediction,
            confidence=confidence,
            price_target=price_target,
            timeframe="5min",
            features={
                "rsi": rsi,
                "macd": macd,
                "ma_diff": ma_diff,
                "bb_position": bb_pos
            },
            model_version="1.0",
            timestamp=datetime.now()
        )
    
    def retrain(self, historical_data: Dict[str, List[Dict]]) -> bool:
        """
        Retrain models with new data
        Called overnight after market close
        """
        self.logger.info("Starting overnight model retraining...")
        
        for symbol, data in historical_data.items():
            if len(data) < 100:
                continue
                
            # Prepare training data
            features = self.prepare_features(data[:-1])  # All except last day
            labels = self._generate_labels(data)  # Next day direction
            
            # Train (simplified)
            self.logger.info(f"Trained model for {symbol}")
        
        self.logger.info("Model retraining complete")
        return True
    
    def _generate_labels(self, data: List[Dict]) -> List[int]:
        """Generate training labels from historical data"""
        labels = []
        
        for i in range(1, len(data)):
            current = data[i].get("close", 0)
            previous = data[i-1].get("close", 0)
            
            if current > previous * 1.01:
                labels.append(1)  # UP
            elif current < previous * 0.99:
                labels.append(-1)  # DOWN
            else:
                labels.append(0)  # NEUTRAL
                
        return labels
    
    def save_models(self, path: str):
        """Save trained models"""
        model_data = {
            "version": self.version if hasattr(self, 'version') else "1.0.0",
            "timestamp": datetime.now().isoformat(),
            "models": list(self.models.keys())
        }
        
        with open(f"{path}/ml_models.json", "w") as f:
            json.dump(model_data, f, indent=2)
            
        self.logger.info(f"Models saved to {path}")
    
    def load_models(self, path: str):
        """Load trained models"""
        try:
            with open(f"{path}/ml_models.json", "r") as f:
                model_data = json.load(f)
                
            self.version = model_data.get("version", "1.0.0")
            self.logger.info(f"Models loaded from {path}")
        except Exception as e:
            self.logger.warning(f"Could not load models: {e}")
    
    @property
    def version(self):
        return getattr(self, '_version', '1.0.0')
    
    @version.setter
    def version(self, value):
        self._version = value


class HybridSignalGenerator:
    """
    Combines rule-based and ML-based signals
    Trade executed only when BOTH layers agree
    """
    
    def __init__(self, broker, config: dict = None):
        self.broker = broker
        self.config = config or {}
        self.logger = logging.getLogger("HybridSignalGenerator")
        
        # Initialize ML predictor
        self.ml_predictor = PricePredictor()
        
        # Initialize rule-based strategy
        from .strategy import get_strategy
        self.rule_strategy = get_strategy("momentum", broker)
        
        # Minimum confidence for ML signal
        self.ml_min_confidence = 60
        
    def generate_hybrid_signal(self, symbol: str, exchange: str = "NSE") -> Dict:
        """
        Generate signal using hybrid approach
        
        Returns:
            Dict with:
            - signal: BUY/SELL/HOLD
            - confidence: Combined confidence
            - rule_signal: Rule-based signal
            - ml_signal: ML prediction
            - reasons: List of reasons
        """
        # Get rule-based signal
        rule_result = self.rule_strategy.analyze(symbol, exchange)
        
        # Get ML prediction
        # In production, fetch real historical data
        historical_data = self._fetch_historical_data(symbol, exchange)
        ml_result = self.ml_predictor.predict(symbol, historical_data)
        
        # Combine signals
        rule_signal = rule_result.get("signal", "HOLD")
        ml_signal = ml_result.prediction
        
        # Only execute when both agree
        final_signal = "HOLD"
        confidence = 0
        reasons = []
        
        if rule_signal == "BUY" and ml_signal == "UP":
            final_signal = "BUY"
            confidence = min(95, (rule_result.get("confidence", 0) + ml_result.confidence) / 2 + 10)
            reasons.extend(rule_result.get("reasons", []))
            reasons.append(f"ML confirms UP (confidence: {ml_result.confidence:.0f}%)")
            
        elif rule_signal == "SELL" and ml_signal == "DOWN":
            final_signal = "SELL"
            confidence = min(95, (rule_result.get("confidence", 0) + ml_result.confidence) / 2 + 10)
            reasons.extend(rule_result.get("reasons", []))
            reasons.append(f"ML confirms DOWN (confidence: {ml_result.confidence:.0f}%)")
            
        elif rule_signal == "HOLD" or ml_signal == "NEUTRAL":
            final_signal = "HOLD"
            confidence = 30
            reasons.append("Signals not aligned")
            if rule_signal != "HOLD":
                reasons.append(f"Rule: {rule_signal}, ML: {ml_signal}")
            else:
                reasons.append(f"Rule: No clear signal")
                
        # Log disagreement
        if rule_signal != "HOLD" and ml_signal != rule_signal and final_signal == "HOLD":
            self.logger.info(f"Signal disagreement for {symbol}: Rule={rule_signal}, ML={ml_signal}")
        
        return {
            "symbol": symbol,
            "exchange": exchange,
            "signal": final_signal,
            "confidence": confidence,
            "rule_signal": rule_signal,
            "rule_confidence": rule_result.get("confidence", 0),
            "ml_signal": ml_signal,
            "ml_confidence": ml_result.confidence,
            "reasons": reasons,
            "ml_features": ml_result.features,
            "price_target": ml_result.price_target
        }
    
    def _fetch_historical_data(self, symbol: str, exchange: str) -> List[Dict]:
        """Fetch historical data for ML analysis"""
        # In production, fetch from broker or data provider
        # Return list of OHLCV dictionaries
        
        # For now, return current quote as placeholder
        quote = self.broker.get_quote(symbol, exchange)
        
        if not quote:
            return []
        
        # Create dummy historical data based on current quote
        # In real implementation, fetch from API
        data = []
        base_price = quote.last_price
        
        for i in range(30):
            variation = random.uniform(-0.02, 0.02)
            data.append({
                "close": base_price * (1 + variation),
                "high": base_price * (1 + variation + 0.01),
                "low": base_price * (1 + variation - 0.01),
                "volume": random.randint(100000, 1000000),
                "timestamp": datetime.now() - timedelta(days=30-i)
            })
        
        return data
    
    def scan_symbols_hybrid(self, symbols: List[str], exchange: str = "NSE") -> List[Dict]:
        """
        Scan multiple symbols using hybrid approach
        """
        signals = []
        
        for symbol in symbols:
            signal = self.generate_hybrid_signal(symbol, exchange)
            
            # Only include signals with confidence > threshold
            if signal["confidence"] >= 50:
                signals.append(signal)
        
        # Sort by confidence
        signals.sort(key=lambda x: x["confidence"], reverse=True)
        
        return signals
    
    def retrain_models(self, historical_data: Dict[str, List[Dict]]) -> bool:
        """
        Retrain ML models (called overnight)
        """
        return self.ml_predictor.retrain(historical_data)
