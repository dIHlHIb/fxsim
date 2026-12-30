function mdlName = build()
%BUILD  Deflection driver telemetry model (headless, discrete, no state).
%   Root ports (in order):
%     In  1 code     fixdt(0,10,0)  scalar  Ts = 1/64 s
%     Out 1 current  fixdt(1,15,8)  scalar  A
%     Out 2 loss     fixdt(0,15,8)  scalar  W
%     Out 3 ampBits  fixdt(0,6,0)   scalar  bits  (= 9)
%     Out 4 wattBits fixdt(0,6,0)   scalar  bits  (= 9)
%
%   Field choices: current (9,3) two's complement, loss (9,3) unsigned.
%   Both fields are rounded to nearest on their own grid (1/8 A, 1/8 W);
%   the root outputs then carry those exact values, so the only error is
%   the single field rounding (<= 1/16 = 16 root LSB for each payload).
%   Frame cost = 9*1*1 + 9*1*1 = 18 bits.

Ts = 0.015625;
mdlName = 'deflection_telemetry';
if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);

set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'SaveOutput', 'on', 'SaveFormat', 'Dataset');

% --- root inport -------------------------------------------------------
add_block('simulink/Sources/In1', [mdlName '/code'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(0,10,0)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));

% --- signed deviation D = code - 197 (exact in double) ----------------
add_block('simulink/Math Operations/Sum', [mdlName '/Deviation'], ...
    'Inputs', '+-', 'OutDataTypeStr', 'double');
add_block('simulink/Sources/Constant', [mdlName '/AdcMidpoint'], ...
    'Value', '197', 'OutDataTypeStr', 'double', 'SampleTime', num2str(Ts));
add_line(mdlName, 'code/1', 'Deviation/1', 'autorouting', 'on');
add_line(mdlName, 'AdcMidpoint/1', 'Deviation/2', 'autorouting', 'on');

% --- current branch: n = round(5*D/8), current = n/8 A ----------------
add_block('simulink/Math Operations/Gain', [mdlName '/CurrentToEighths'], ...
    'Gain', '5/8', 'OutDataTypeStr', 'double');
add_block('simulink/Math Operations/Rounding Function', [mdlName '/CurrentRound'], ...
    'Operator', 'round');
add_block('simulink/Math Operations/Gain', [mdlName '/CurrentScale'], ...
    'Gain', '1/8', 'OutDataTypeStr', 'fixdt(1,15,8)');
add_line(mdlName, 'Deviation/1', 'CurrentToEighths/1', 'autorouting', 'on');
add_line(mdlName, 'CurrentToEighths/1', 'CurrentRound/1', 'autorouting', 'on');
add_line(mdlName, 'CurrentRound/1', 'CurrentScale/1', 'autorouting', 'on');

% --- loss branch: m = round(D^2/256), loss = m/8 W -------------------
add_block('simulink/Math Operations/Math Function', [mdlName '/SquareDeviation'], ...
    'Operator', 'square', 'OutDataTypeStr', 'double');
add_block('simulink/Math Operations/Gain', [mdlName '/LossToEighths'], ...
    'Gain', '1/256', 'OutDataTypeStr', 'double');
add_block('simulink/Math Operations/Rounding Function', [mdlName '/LossRound'], ...
    'Operator', 'round');
add_block('simulink/Math Operations/Gain', [mdlName '/LossScale'], ...
    'Gain', '1/8', 'OutDataTypeStr', 'fixdt(0,15,8)');
add_line(mdlName, 'Deviation/1', 'SquareDeviation/1', 'autorouting', 'on');
add_line(mdlName, 'SquareDeviation/1', 'LossToEighths/1', 'autorouting', 'on');
add_line(mdlName, 'LossToEighths/1', 'LossRound/1', 'autorouting', 'on');
add_line(mdlName, 'LossRound/1', 'LossScale/1', 'autorouting', 'on');

% --- width indicators (configuration constants) -----------------------
add_block('simulink/Sources/Constant', [mdlName '/AmpBitsConst'], ...
    'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SampleTime', num2str(Ts));
add_block('simulink/Sources/Constant', [mdlName '/WattBitsConst'], ...
    'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SampleTime', num2str(Ts));

% --- root outports ----------------------------------------------------
add_block('simulink/Sinks/Out1', [mdlName '/current'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(1,15,8)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdlName '/loss'], ...
    'Port', '2', 'OutDataTypeStr', 'fixdt(0,15,8)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdlName '/ampBits'], ...
    'Port', '3', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdlName '/wattBits'], ...
    'Port', '4', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));

add_line(mdlName, 'CurrentScale/1', 'current/1', 'autorouting', 'on');
add_line(mdlName, 'LossScale/1', 'loss/1', 'autorouting', 'on');
add_line(mdlName, 'AmpBitsConst/1', 'ampBits/1', 'autorouting', 'on');
add_line(mdlName, 'WattBitsConst/1', 'wattBits/1', 'autorouting', 'on');

end
