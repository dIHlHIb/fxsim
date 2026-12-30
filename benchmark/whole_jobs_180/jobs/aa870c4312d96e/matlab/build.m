function mdl = build()
% Builds the air-pocket counter model in memory and returns its name.
%   Window: five observations (1 = air, 0 = liquid), initially all liquid.
%   Flush  -> window becomes all liquid (Strobe ignored).
%   Strobe -> drop oldest, append air if Echo >= 12.25 mV, else liquid.
%   Interfaces = number of adjacent differing pairs among the four pairs.
%   Oldest     = oldest code in the window.
% Both outputs are computed from the window after this tick's update.

mdl = 'air_pocket_counter';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625');

% ---- root inports: Echo, Strobe, Flush ----
inNames = {'Echo', 'Strobe', 'Flush'};
inTypes = {'fixdt(0,9,2)', 'fixdt(0,2,1)', 'fixdt(0,2,1)'};
for k = 1:3
    b = [mdl '/' inNames{k}];
    pos = [30, 40 + 70*(k-1), 60, 54 + 70*(k-1)];
    add_block('simulink/Sources/In1', b, 'Port', num2str(k), 'OutDataTypeStr', inTypes{k}, 'SampleTime', '0.0625', 'PortDimensions', '1', 'Position', pos);
end

% ---- window logic (MATLAB Function block) ----
fcnPath = [mdl '/Window'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnPath, 'Position', [190, 40, 320, 200]);
L = cell(0, 1);
L{end+1} = 'function [Interfaces, Oldest] = windowCount(Echo, Strobe, Flush)';
L{end+1} = 'persistent w';
L{end+1} = 'if isempty(w)';
L{end+1} = '    w = zeros(1, 5);';
L{end+1} = 'end';
L{end+1} = 'if double(Flush) ~= 0';
L{end+1} = '    w = zeros(1, 5);';
L{end+1} = 'elseif double(Strobe) ~= 0';
L{end+1} = '    if double(Echo) >= 12.25';
L{end+1} = '        c = 1;';
L{end+1} = '    else';
L{end+1} = '        c = 0;';
L{end+1} = '    end';
L{end+1} = '    w = [w(2:5), c];';
L{end+1} = 'end';
L{end+1} = 'Interfaces = 0;';
L{end+1} = 'for i = 1:4';
L{end+1} = '    if w(i) ~= w(i+1)';
L{end+1} = '        Interfaces = Interfaces + 1;';
L{end+1} = '    end';
L{end+1} = 'end';
L{end+1} = 'Oldest = w(1);';
L{end+1} = 'end';
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnPath);
chart.Script = strjoin(L, newline);
set_param(mdl, 'SimulationCommand', 'update');

% ---- explicit output types (exact value conversion) ----
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToInterfaces'], 'OutDataTypeStr', 'fixdt(0,4,1)', 'Position', [380, 60, 420, 90]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToOldest'], 'OutDataTypeStr', 'fixdt(0,2,1)', 'Position', [380, 150, 420, 180]);

% ---- root outports: Interfaces, Oldest ----
outNames = {'Interfaces', 'Oldest'};
for k = 1:2
    pos = [480, 60 + 90*(k-1), 510, 74 + 90*(k-1)];
    add_block('simulink/Sinks/Out1', [mdl '/' outNames{k}], 'Port', num2str(k), 'SampleTime', '0.0625', 'Position', pos);
end

% ---- wiring ----
add_line(mdl, 'Echo/1', 'Window/1', 'autorouting', 'on');
add_line(mdl, 'Strobe/1', 'Window/2', 'autorouting', 'on');
add_line(mdl, 'Flush/1', 'Window/3', 'autorouting', 'on');
add_line(mdl, 'Window/1', 'ToInterfaces/1', 'autorouting', 'on');
add_line(mdl, 'Window/2', 'ToOldest/1', 'autorouting', 'on');
add_line(mdl, 'ToInterfaces/1', 'Interfaces/1', 'autorouting', 'on');
add_line(mdl, 'ToOldest/1', 'Oldest/1', 'autorouting', 'on');
end
