function mdl = build()
%BUILD  Wax bath thermal emulator (closed loop, discrete, 0.5 s period).
%   Returns the name of the loaded Simulink model.
%
%   All internal arithmetic is double precision on values that are exact
%   multiples of 1/16 (the fixdt(1,13,4) grid), so every step is exact:
%     desired = 0.75*(request - T)                 (exact: multiple of 1/64)
%     effort  = clip(floor(16*desired + 0.5)/16)   (round to 1/16, ties -> +inf)
%               to [-1.25, 2]
%     bath    = clip(T + effort - draw, 0, 20)
%   Root ports: in request, draw; out effort, bath (fixdt(1,13,4), 0.5 s).

mdl = 'wax_bath_emulator';
T   = 'fixdt(1,13,4)';
Ts  = '0.5';

if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
load_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'SaveOutput', 'off', 'SaveFormat', 'Structure', ...
    'ReturnWorkspaceOutputs', 'off');

R = 'simulink/Sources/In1';
O = 'simulink/Sinks/Out1';
C = 'simulink/Commonly Used Blocks/Data Type Conversion';
SM = 'simulink/Math Operations/Sum';
G = 'simulink/Math Operations/Gain';
B = 'simulink/Math Operations/Bias';
RF = 'simulink/Math Operations/Rounding Function';
SAT = 'simulink/Discontinuities/Saturation';
UD = 'simulink/Discrete/Unit Delay';

% root inports (port order: request, draw)
add_block(R, [mdl '/request'], 'Port', '1', 'OutDataTypeStr', T, 'SampleTime', Ts, ...
    'Position', [30 60 60 74]);
add_block(R, [mdl '/draw'], 'Port', '2', 'OutDataTypeStr', T, 'SampleTime', Ts, ...
    'Position', [30 260 60 274]);

add_block(C, [mdl '/req_dbl'], 'OutDataTypeStr', 'double', 'Position', [100 55 140 80]);
add_block(C, [mdl '/draw_dbl'], 'OutDataTypeStr', 'double', 'Position', [100 255 140 280]);

% state: bath temperature (above ambient), initial 6 C, stored as double
add_block(UD, [mdl '/bath_state'], 'InitialCondition', '6', 'SampleTime', Ts, ...
    'Position', [330 120 360 150]);

% error = request - T
add_block(SM, [mdl '/error'], 'Inputs', '+-', 'Position', [200 70 230 100]);
% 0.75 * error, expressed in 1/16 units: 12*error_real
add_block(G, [mdl '/x16'], 'Gain', '12', 'Position', [260 70 300 100]);
add_block(B, [mdl '/plus_half'], 'Bias', '0.5', 'Position', [320 70 350 100]);
add_block(RF, [mdl '/round_floor'], 'Operator', 'floor', 'Position', [370 70 400 100]);
add_block(G, [mdl '/to_degC'], 'Gain', '1/16', 'Position', [420 70 460 100]);
add_block(SAT, [mdl '/effort_clip'], 'UpperLimit', '2', 'LowerLimit', '-1.25', ...
    'Position', [480 70 510 100]);

% bath = clip(T + effort - draw, 0, 20)
add_block(SM, [mdl '/bath_sum'], 'Inputs', '++-', 'Position', [480 150 510 200]);
add_block(SAT, [mdl '/bath_clip'], 'UpperLimit', '20', 'LowerLimit', '0', ...
    'Position', [560 160 590 190]);

% outputs
add_block(C, [mdl '/effort_fx'], 'OutDataTypeStr', T, 'Position', [560 70 600 100]);
add_block(C, [mdl '/bath_fx'], 'OutDataTypeStr', T, 'Position', [640 160 680 190]);
add_block(O, [mdl '/effort'], 'Port', '1', 'OutDataTypeStr', T, 'SampleTime', Ts, ...
    'Position', [660 70 690 84]);
add_block(O, [mdl '/bath'], 'Port', '2', 'OutDataTypeStr', T, 'SampleTime', Ts, ...
    'Position', [720 170 750 184]);

% wiring
add_line(mdl, 'request/1', 'req_dbl/1');
add_line(mdl, 'draw/1', 'draw_dbl/1');
add_line(mdl, 'req_dbl/1', 'error/1');
add_line(mdl, 'bath_state/1', 'error/2');
add_line(mdl, 'error/1', 'x16/1');
add_line(mdl, 'x16/1', 'plus_half/1');
add_line(mdl, 'plus_half/1', 'round_floor/1');
add_line(mdl, 'round_floor/1', 'to_degC/1');
add_line(mdl, 'to_degC/1', 'effort_clip/1');
add_line(mdl, 'effort_clip/1', 'effort_fx/1');
add_line(mdl, 'effort_clip/1', 'bath_sum/2');
add_line(mdl, 'bath_state/1', 'bath_sum/1');
add_line(mdl, 'draw_dbl/1', 'bath_sum/3');
add_line(mdl, 'bath_sum/1', 'bath_clip/1');
add_line(mdl, 'bath_clip/1', 'bath_state/1');
add_line(mdl, 'bath_clip/1', 'bath_fx/1');
add_line(mdl, 'effort_fx/1', 'effort/1');
add_line(mdl, 'bath_fx/1', 'bath/1');

end
