function mdl = build()
%BUILD  Construct the microscope lift regulator model in memory.
%   Returns the name of the loaded Simulink model.
%
%   Root ports: Inport setpoint, Inport position, Outport drive.
%   Control law per tick (exact on the 1/16 grid):
%     e     = setpoint - position                       [mm]
%     inc   = 0 if |e| <= 0.125, else 0.25*e            [V]  (full error)
%     inc   = clamp(inc, -0.375, 0.625)                 [V]
%     u     = clamp(u_prev + inc, -5.5, 7.25)           [V]
%     drive = round-half-up(u*16)/16                    [V]
%   u_prev is -0.5 V before tick 0 and the previous drive afterwards.

mdl = 'lift_regulator';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

Ts = '0.03125';

% --- Root inports -------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/setpoint'], 'Position', [60 60 90 74]);
set_param([mdl '/setpoint'], 'OutDataTypeStr', 'fixdt(1,10,4)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

add_block('simulink/Sources/In1', [mdl '/position'], 'Position', [60 150 90 164]);
set_param([mdl '/position'], 'OutDataTypeStr', 'fixdt(1,10,4)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

% --- Previous command state (initial -0.5 V) ----------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/prev_drive'], ...
    'Position', [260 130 300 160]);
set_param([mdl '/prev_drive'], 'InitialCondition', '-0.5', 'SampleTime', Ts);

% --- Control law --------------------------------------------------------
add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/regulator'], ...
    'Position', [150 70 230 150]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', [mdl '/regulator']);
ch.Script = [ ...
'function drive = regulator(setpoint, position, prev_drive)', newline, ...
'% Exact arithmetic on the 1/16 grid; intermediates are multiples of 1/64.', newline, ...
'e = double(setpoint) - double(position);', newline, ...
'inc = 0;', newline, ...
'if abs(e) > 0.125', newline, ...
'    inc = 0.25 * e;', newline, ...
'end', newline, ...
'inc = min(max(inc, -0.375), 0.625);', newline, ...
'u = double(prev_drive) + inc;', newline, ...
'u = min(max(u, -5.5), 7.25);', newline, ...
'drive = floor(u * 16 + 0.5) / 16;', newline, ...
'end', newline];

% Control law output is double (exact 1/16 grid values); the word type is set by the conversion below.
dDrive = ch.find('-isa', 'Stateflow.Data', 'Name', 'drive');
dDrive.DataType = 'double';

% --- Root outport -------------------------------------------------------
add_block('simulink/Sinks/Out1', [mdl '/drive'], 'Position', [420 90 450 104]);
set_param([mdl '/drive'], 'OutDataTypeStr', 'fixdt(1,9,4)', 'SampleTime', Ts);

% --- Wiring -------------------------------------------------------------
add_line(mdl, 'setpoint/1', 'regulator/1');
add_line(mdl, 'position/1', 'regulator/2');
add_line(mdl, 'prev_drive/1', 'regulator/3');
add_line(mdl, 'regulator/1', 'prev_drive/1');
% Explicit conversion to the drive word type fixdt(1,9,4) (exact: value is on the 1/16 grid)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/to_drive_type'], ...
    'Position', [330 90 370 104]);
set_param([mdl '/to_drive_type'], 'OutDataTypeStr', 'fixdt(1,9,4)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_line(mdl, 'regulator/1', 'to_drive_type/1');
add_line(mdl, 'to_drive_type/1', 'drive/1');

% --- Solver: fixed-step discrete at the port period ---------------------
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', 'inf');
end
