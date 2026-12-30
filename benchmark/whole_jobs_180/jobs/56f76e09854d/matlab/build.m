function name = build()
%BUILD  Printhead registration packet (no state, zero latency).
%  Returns the name of the loaded, unsaved Simulink model.
%
%  Payload allocation: origin W = 9 bits (I = 4), offset W = 7 bits (I = 4),
%  per-tick cost 9 + 3*7 = 30 bits (limit 31).
%
%  Arithmetic (p, h are pilot/heads in volts; all values dyadic, exact in double):
%    origin code  c_o = floor(20*p + 1.5)              scale 2^-5 mm  (q = 1/32)
%    offset lane  dv  = h - p
%                 x   = 5*dv + |dv|    (= 6*dv if dv>=0, 4*dv if dv<0; = 8 x mm target)
%                 x   = saturate(x, -56, 56)           (+-7 mm clip, in 1/8 mm units)
%                 c_f = floor(x + 0.5)                 scale 2^-3 mm  (q = 1/8)
%    outputs    origin = c_o/32, offset = c_f/8        (ties toward +inf)

name = 'printhead_registration';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625', 'StopTime', '1');
set_param(name, 'SaveOutput', 'on', 'SaveFormat', 'Dataset', ...
    'ReturnWorkspaceOutputs', 'on', 'SignalLogging', 'off');

Ts = '0.015625';
FIN = 'fixdt(1,13,6)';
FOUT = 'fixdt(1,18,10)';
FBITS = 'fixdt(0,7,1)';

% ---- root inports
add_block('simulink/Sources/In1', [name '/pilot'], 'Port', '1', ...
    'OutDataTypeStr', FIN, 'SampleTime', Ts, 'Position', [30 60 60 74]);
add_block('simulink/Sources/In1', [name '/heads'], 'Port', '2', ...
    'PortDimensions', '3', 'OutDataTypeStr', FIN, 'SampleTime', Ts, ...
    'Position', [30 220 60 234]);

% ---- exact casts of inputs to double (unit gains; values are multiples of 2^-6)
add_block('simulink/Math Operations/Gain', [name '/pilotD'], 'Gain', '1', ...
    'OutDataTypeStr', 'double', 'Position', [100 60 140 74]);
add_block('simulink/Math Operations/Gain', [name '/headsD'], 'Gain', '1', ...
    'OutDataTypeStr', 'double', 'Position', [100 220 140 234]);
add_line(name, 'pilot/1', 'pilotD/1', 'autorouting', 'on');
add_line(name, 'heads/1', 'headsD/1', 'autorouting', 'on');

% ---- origin path: c_o = floor(20 p + 1.5)
add_block('simulink/Math Operations/Gain', [name '/oGain'], 'Gain', '20', ...
    'Position', [180 50 220 80]);
add_block('simulink/Math Operations/Bias', [name '/oBias'], 'Bias', '1.5', ...
    'Position', [250 50 290 80]);
add_block('simulink/Math Operations/Rounding Function', [name '/oFloor'], ...
    'Operator', 'floor', 'Position', [320 50 360 80]);
add_block('simulink/Math Operations/Gain', [name '/oScale'], 'Gain', '1/32', ...
    'Position', [390 50 430 80]);
add_block('simulink/Math Operations/Gain', [name '/oCast'], 'Gain', '1', ...
    'OutDataTypeStr', FOUT, 'Position', [460 50 500 80]);
add_line(name, 'pilotD/1', 'oGain/1', 'autorouting', 'on');
add_line(name, 'oGain/1', 'oBias/1', 'autorouting', 'on');
add_line(name, 'oBias/1', 'oFloor/1', 'autorouting', 'on');
add_line(name, 'oFloor/1', 'oScale/1', 'autorouting', 'on');
add_line(name, 'oScale/1', 'oCast/1', 'autorouting', 'on');

% ---- offset path
add_block('simulink/Math Operations/Sum', [name '/dv'], 'Inputs', '+-', ...
    'Position', [180 200 210 240]);
add_block('simulink/Math Operations/Gain', [name '/g5'], 'Gain', '5', ...
    'Position', [250 170 290 200]);
add_block('simulink/Math Operations/Abs', [name '/absdv'], ...
    'Position', [250 250 290 280]);
add_block('simulink/Math Operations/Sum', [name '/xSum'], 'Inputs', '++', ...
    'Position', [320 210 350 250]);
add_block('simulink/Discontinuities/Saturation', [name '/clip'], ...
    'UpperLimit', '56', 'LowerLimit', '-56', 'Position', [380 210 420 250]);
add_block('simulink/Math Operations/Bias', [name '/fBias'], 'Bias', '0.5', ...
    'Position', [440 210 480 250]);
add_block('simulink/Math Operations/Rounding Function', [name '/fFloor'], ...
    'Operator', 'floor', 'Position', [500 210 540 250]);
add_block('simulink/Math Operations/Gain', [name '/fScale'], 'Gain', '1/8', ...
    'Position', [560 210 600 250]);
add_block('simulink/Math Operations/Gain', [name '/fCast'], 'Gain', '1', ...
    'OutDataTypeStr', FOUT, 'Position', [620 210 660 250]);
add_line(name, 'headsD/1', 'dv/1', 'autorouting', 'on');
add_line(name, 'pilotD/1', 'dv/2', 'autorouting', 'on');
add_line(name, 'dv/1', 'g5/1', 'autorouting', 'on');
add_line(name, 'dv/1', 'absdv/1', 'autorouting', 'on');
add_line(name, 'g5/1', 'xSum/1', 'autorouting', 'on');
add_line(name, 'absdv/1', 'xSum/2', 'autorouting', 'on');
add_line(name, 'xSum/1', 'clip/1', 'autorouting', 'on');
add_line(name, 'clip/1', 'fBias/1', 'autorouting', 'on');
add_line(name, 'fBias/1', 'fFloor/1', 'autorouting', 'on');
add_line(name, 'fFloor/1', 'fScale/1', 'autorouting', 'on');
add_line(name, 'fScale/1', 'fCast/1', 'autorouting', 'on');

% ---- payload word lengths (constant over every tick)
add_block('simulink/Sources/Constant', [name '/originBitsC'], 'Value', '9', ...
    'OutDataTypeStr', FBITS, 'SampleTime', Ts, 'Position', [480 320 520 340]);
add_block('simulink/Sources/Constant', [name '/offsetBitsC'], 'Value', '7', ...
    'OutDataTypeStr', FBITS, 'SampleTime', Ts, 'Position', [480 370 520 390]);

% ---- root outports
add_block('simulink/Sinks/Out1', [name '/origin'], 'Port', '1', ...
    'OutDataTypeStr', FOUT, 'Position', [560 50 590 64]);
add_block('simulink/Sinks/Out1', [name '/offset'], 'Port', '2', ...
    'OutDataTypeStr', FOUT, 'Position', [700 210 730 224]);
add_block('simulink/Sinks/Out1', [name '/originBits'], 'Port', '3', ...
    'OutDataTypeStr', FBITS, 'Position', [560 320 590 334]);
add_block('simulink/Sinks/Out1', [name '/offsetBits'], 'Port', '4', ...
    'OutDataTypeStr', FBITS, 'Position', [560 370 590 384]);
add_line(name, 'oCast/1', 'origin/1', 'autorouting', 'on');
add_line(name, 'fCast/1', 'offset/1', 'autorouting', 'on');
add_line(name, 'originBitsC/1', 'originBits/1', 'autorouting', 'on');
add_line(name, 'offsetBitsC/1', 'offsetBits/1', 'autorouting', 'on');
end
