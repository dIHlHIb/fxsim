function mdl = build()
% Focus carriage tracker: discrete, period T = 0.125 s, zero offset.
% Root ports: Inport aim, Outports position and residual.
% State: a Unit Delay holding the previous commanded position (starts at 0).
mdl = 'focus_carriage';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
T = '0.125';

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', T, 'StartTime', '0', 'StopTime', '10');

ain = [mdl '/aim'];
add_block('simulink/Sources/In1', ain, 'Position', [30 60 60 74]);
set_param(ain, 'OutDataTypeStr', 'fixdt(1,10,4)', 'SampleTime', T, 'PortDimensions', '1', 'SignalType', 'real');

ud = [mdl '/prevCommand'];
add_block('simulink/Discrete/Unit Delay', ud, 'Position', [150 120 190 150]);
set_param(ud, 'InitialCondition', '0', 'SampleTime', T);

fc = [mdl '/tracker'];
add_block('simulink/User-Defined Functions/MATLAB Function', fc, 'Position', [260 50 400 160]);

pout = [mdl '/position'];
add_block('simulink/Sinks/Out1', pout, 'Position', [480 60 510 74]);
set_param(pout, 'OutDataTypeStr', 'fixdt(1,10,4)', 'SampleTime', T, 'PortDimensions', '1', 'SignalType', 'real');
rout = [mdl '/residual'];
add_block('simulink/Sinks/Out1', rout, 'Position', [480 130 510 144]);
set_param(rout, 'OutDataTypeStr', 'fixdt(1,12,4)', 'SampleTime', T, 'PortDimensions', '1', 'SignalType', 'real');

% Law in units of 1/16 mm (integer-valued doubles, exact). Outputs are fi-typed.
code = { ...
 'function [position, residual] = tracker(aim, prev)'
 '% a, p, c, r are in units of 1/16 mm'
 'a = round(double(aim) * 16);'
 'p = round(double(prev) * 16);'
 'g = a - p;'
 'm = floor(g / 4);'
 'if m > 12'
 '    m = 12;'
 'end'
 'c = p + m;'
 'if c > 144'
 '    c = 144;'
 'elseif c < -144'
 '    c = -144;'
 'end'
 'position = fi(c / 16, 1, 10, 4);'
 'r = (a - c) / 16;'
 'if r > 127.9375'
 '    r = 127.9375;'
 'elseif r < -128'
 '    r = -128;'
 'end'
 'residual = fi(r, 1, 12, 4);'};

rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fc);
chart.Script = strjoin(code, newline);

d = chart.find('-isa', 'Stateflow.Data');
for k = 1:numel(d)
    switch d(k).Name
        case {'aim', 'prev'}
            d(k).Scope = 'Input';  d(k).DataType = 'fixdt(1,10,4)';
        case 'position'
            d(k).Scope = 'Output'; d(k).DataType = 'fixdt(1,10,4)';
        case 'residual'
            d(k).Scope = 'Output'; d(k).DataType = 'fixdt(1,12,4)';
    end
end

add_line(mdl, 'aim/1', 'tracker/1', 'autorouting', 'on');
add_line(mdl, 'prevCommand/1', 'tracker/2', 'autorouting', 'on');
add_line(mdl, 'tracker/1', 'position/1', 'autorouting', 'on');
add_line(mdl, 'tracker/1', 'prevCommand/1', 'autorouting', 'on');
add_line(mdl, 'tracker/2', 'residual/1', 'autorouting', 'on');
set_param(mdl, 'SimulationCommand', 'update');
end
