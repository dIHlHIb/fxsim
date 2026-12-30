function mdl = build()
%BUILD  Speed-servo hand/auto transfer model (discrete, Ts = 1/128 s).
%   Returns the name of the loaded Simulink model.
%   Root ports: In SpeedGap, Hand, Auto; Out Drive, Trim.

mdl = 'flywheel_servo';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0078125', 'SaveFormat', 'Array');
Ts = '0.0078125';

% ---- root inports -------------------------------------------------------
inN = {'SpeedGap', 'Hand', 'Auto'};
inT = {'fixdt(1,10,4)', 'fixdt(1,7,4)', 'fixdt(0,2,1)'};
for i = 1:3
    b = [mdl '/' inN{i}];
    add_block('simulink/Sources/In1', b, 'Position', [30, 30 + 60*(i-1), 60, 44 + 60*(i-1)]);
    set_param(b, 'Port', num2str(i), 'OutDataTypeStr', inT{i}, ...
        'PortDimensions', '1', 'SampleTime', Ts);
end

% ---- input conversions to double (all arithmetic is exact in double) ----
for i = 1:3
    d = [mdl '/ToDbl_' inN{i}];
    add_block('simulink/Signal Attributes/Data Type Conversion', d, ...
        'Position', [110, 30 + 60*(i-1), 160, 60 + 60*(i-1)]);
    set_param(d, 'OutDataTypeStr', 'double');
    add_line(mdl, [inN{i} '/1'], ['ToDbl_' inN{i} '/1']);
end

% ---- stored trim (state) ------------------------------------------------
ud = [mdl '/TrimState'];
add_block('simulink/Discrete/Unit Delay', ud, 'Position', [110, 260, 160, 290]);
set_param(ud, 'InitialCondition', '0', 'SampleTime', Ts);
udd = [mdl '/TrimPrevToDbl'];
add_block('simulink/Signal Attributes/Data Type Conversion', udd, ...
    'Position', [190, 260, 240, 290]);
set_param(udd, 'OutDataTypeStr', 'double');
add_line(mdl, 'TrimState/1', 'TrimPrevToDbl/1');

% ---- control law (MATLAB Function block) --------------------------------
fb = [mdl '/ServoLaw'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, ...
    'Position', [280, 80, 400, 200]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
chart.Script = [ ...
 'function [Drive, Trim] = servo_law(SpeedGap, Hand, Auto, TrimPrev)' newline ...
 '% P = 0.5*SpeedGap (exact in double).' newline ...
 'P = 0.5*SpeedGap;' newline ...
 'if Auto > 0.5' newline ...
 '    % increment: SpeedGap/8 floored to a 1/16 V grid' newline ...
 '    inc = floor(2*SpeedGap)/16;' newline ...
 '    tent = TrimPrev + inc;' newline ...
 '    test = P + tent;' newline ...
 '    if (test > 7 && inc > 0) || (test < -6 && inc < 0)' newline ...
 '        Trim = TrimPrev;' newline ...
 '    else' newline ...
 '        Trim = tent;' newline ...
 '    end' newline ...
 '    Drive = min(max(P + Trim, -6), 7);' newline ...
 'else' newline ...
 '    Drive = Hand;' newline ...
 '    Trim = Hand - P;' newline ...
 'end' newline ...
 'end' newline];

% ---- output conversions -------------------------------------------------
dd = [mdl '/DriveConv'];
add_block('simulink/Signal Attributes/Data Type Conversion', dd, ...
    'Position', [450, 80, 500, 110]);
set_param(dd, 'OutDataTypeStr', 'fixdt(1,9,5)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
tc = [mdl '/TrimConv'];
add_block('simulink/Signal Attributes/Data Type Conversion', tc, ...
    'Position', [450, 200, 500, 230]);
set_param(tc, 'OutDataTypeStr', 'fixdt(1,15,5)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');

% ---- root outports --------------------------------------------------------
outN = {'Drive', 'Trim'};
for i = 1:2
    b = [mdl '/' outN{i}];
    add_block('simulink/Sinks/Out1', b, 'Position', [560, 90 + 120*(i-1), 590, 104 + 120*(i-1)]);
    set_param(b, 'Port', num2str(i), 'SampleTime', Ts);
end

% ---- wiring ---------------------------------------------------------------
add_line(mdl, 'ToDbl_SpeedGap/1', 'ServoLaw/1');
add_line(mdl, 'ToDbl_Hand/1',     'ServoLaw/2');
add_line(mdl, 'ToDbl_Auto/1',     'ServoLaw/3');
add_line(mdl, 'TrimPrevToDbl/1',  'ServoLaw/4');
add_line(mdl, 'ServoLaw/1', 'DriveConv/1');
add_line(mdl, 'ServoLaw/2', 'TrimConv/1');
add_line(mdl, 'DriveConv/1', 'Drive/1');
add_line(mdl, 'TrimConv/1', 'Trim/1');
add_line(mdl, 'TrimConv/1', 'TrimState/1');
end
