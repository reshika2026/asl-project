# Evaluation & Performance Report

## Model A (Static MLP)
- Test samples: `4758`
- Accuracy: `0.9960` | Macro-F1: `0.9961` | Precision: `0.9961` | Recall: `0.9961`
- PyTorch CPU: `0.2177 ms` (`4594.3 FPS`)
- ONNX Runtime CPU: `0.0475 ms` (`21041.1 FPS`), max prob diff `7e-07`
- Features + ONNX end-to-end: `0.3749 ms` (`2667.4 FPS`)
- Unknown-sign False Acceptance Rate (random non-ASL poses): `{'0.6': 0.874, '0.8': 0.744, '0.9': 0.628}`

## Model B (Dynamic TCN)
- Test samples: `15` across `['IDLE', 'J', 'Z']`
- Accuracy: `0.9333` | Macro-F1: `0.9327`
- PyTorch CPU: `3.6416 ms` (`274.6 FPS`)
- ONNX Runtime CPU: `0.3655 ms` (`2735.7 FPS`), max prob diff `1e-07`

- Process RSS Memory: `396.7 MB`
