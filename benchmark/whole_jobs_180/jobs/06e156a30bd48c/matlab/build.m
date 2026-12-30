function name = build()
% Builds the reversible print drum registration model in memory and returns its name.
% Root ports: Inport 1 Mark (fixdt(0,5,1)), Inport 2 Reverse (fixdt(0,2,1)),
% Outport 1 Shift (fixdt(1,7,4)); all at 0.125 s, discrete, no latency.
name = 'print_drum_registration';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'SingleTaskRateTransMsg', 'none');

% Root inports
inM = add_block('simulink/Sources/In1', [name '/Mark'], 'MakeNameUnique', 'off');
set_param(inM, 'Port', '1', 'OutDataTypeStr', 'fixdt(0,5,1)', ...
    'SampleTime', '0.125', 'PortDimensions', '1', 'Position', [30 60 60 74]);
inR = add_block('simulink/Sources/In1', [name '/Reverse'], 'MakeNameUnique', 'off');
set_param(inR, 'Port', '2', 'OutDataTypeStr', 'fixdt(0,2,1)', ...
    'SampleTime', '0.125', 'PortDimensions', '1', 'Position', [30 140 60 154]);

% Combinational mapping (MATLAB Function block, no state)
fcn = add_block('simulink/User-Defined Functions/MATLAB Function', [name '/DrumMap'], ...
    'MakeNameUnique', 'off', 'Position', [130 50 260 160]);
charts = sfroot().find('-isa', 'Stateflow.EMChart');
chart = [];
for i = 1:numel(charts)
    if strcmp(charts(i).Path, [name '/DrumMap'])
        chart = charts(i);
    end
end
nl = char(10);
src = ['function y = drumMap(mark, reverse)' nl ...
    '%#codegen' nl ...
    'F = [-18 7 -3 11 0 25 -9 13 -11 4 16 -6];' nl ...
    'm = round(double(mark));' nl ...
    'if m < 0' nl '    m = 0;' nl 'end' nl ...
    'if m > 11' nl '    m = 11;' nl 'end' nl ...
    'if double(reverse) >= 0.5' nl ...
    '    v = -F(12 - m);' nl ...
    'else' nl ...
    '    v = F(m + 1);' nl ...
    'end' nl ...
    'y = v / 16;' nl 'end' nl];
if isempty(chart)
    error('build:noChart', 'MATLAB Function block script could not be located.');
end
chart.Script = src;

% Convert the value to the Shift output format (exact: stored integer = 16*mm)
cv = add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ToShift'], ...
    'MakeNameUnique', 'off', 'Position', [300 85 360 115]);
set_param(cv, 'OutDataTypeStr', 'fixdt(1,7,4)');

% Root outport
outS = add_block('simulink/Sinks/Out1', [name '/Shift'], 'MakeNameUnique', 'off');
set_param(outS, 'Port', '1', 'Position', [400 90 430 104]);

add_line(name, 'Mark/1', 'DrumMap/1', 'autorouting', 'on');
add_line(name, 'Reverse/1', 'DrumMap/2', 'autorouting', 'on');
add_line(name, 'DrumMap/1', 'ToShift/1', 'autorouting', 'on');
add_line(name, 'ToShift/1', 'Shift/1', 'autorouting', 'on');
end
