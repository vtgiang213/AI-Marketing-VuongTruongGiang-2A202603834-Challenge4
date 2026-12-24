"""Đọc 29 criteria và mức của từng criteria từ Challenge 3, không chép lại."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'evaluator'))
import evaluate
RULES = evaluate.rules()
