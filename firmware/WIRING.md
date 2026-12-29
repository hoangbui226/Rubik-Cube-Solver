# Wiring RP2040 Zero -> 6 driver

Ghi ngày 2026-12-28. Số chân là số GP in trên board.

| Driver | Mặt | STEP | DIR |
|---|---|---|---|
| U1 | B (sau, cam) | GP1 | GP2 |
| U2 | R (phải, xanh dương) | GP3 | GP4 |
| U3 | F (trước, đỏ) | GP5 | GP6 |
| U4 | L (trái, xanh lá) | GP7 | GP8 |
| U5 | D (dưới, vàng) | GP15 | GP14 |
| U6 | U (trên, trắng) | GP26 | GP27 |

**EN: GP0**, dùng chung cho cả 6 driver, qua một điện trở 10k chung. Mỗi chân STEP và DIR có một điện trở 10k riêng.

Sơ đồ đầy đủ (nguồn, Wago, tụ, điện trở, diode, motor): `PCB/rubik_solver_rp2040/rubik_solver_rp2040.pdf`.
