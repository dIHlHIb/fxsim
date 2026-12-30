function mdl = build()
% Builds the reversible inspection-head reorder model in memory and returns its name.
mdl = 'reorder_probe';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0078125', 'StopTime', '1');

% Root inports: name, type, dimensions
inNames = {'strip', 'origin', 'backward'};
inTypes = {'fixdt(1,13,7)', 'fixdt(0,3,1)', 'fixdt(0,2,1)'};
inDims  = {'4', '1', '1'};
for i = 1:3
    p = [mdl '/' inNames{i}];
    add_block('simulink/Sources/In1', p, ...
        'Position', [30, 40 + 70*(i-1), 60, 54 + 70*(i-1)]);
    set_param(p, 'OutDataTypeStr', inTypes{i}, 'PortDimensions', inDims{i}, ...
        'SampleTime', '0.0078125', 'Interpolate', 'off');
end

% Reorder logic (MATLAB Function block)
fn = [mdl '/reorder'];
add_block('simulink/User-Defined Functions/MATLAB Function', fn, ...
    'Position', [150, 40, 300, 200]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fn);
ch.Script = [ ...
'function pins = reorder(strip, origin, backward)' newline ...
'% Stored integers are the codes; copy words unchanged.' newline ...
'pins = strip;' newline ...
'c = double(storedInteger(origin));' newline ...
'b = double(storedInteger(backward));' newline ...
'for k = 0:3' newline ...
'    if b == 0' newline ...
'        p = mod(c + k, 4);' newline ...
'    else' newline ...
'        p = mod(c - k, 4);' newline ...
'    end' newline ...
'    pins(k+1) = strip(p+1);' newline ...
'end' newline];
d = ch.find('-isa', 'Stateflow.Data');
for j = 1:numel(d)
    switch d(j).Name
        case 'strip',    d(j).Scope = 'Input';  d(j).DataType = 'fixdt(1,13,7)';
        case 'origin',   d(j).Scope = 'Input';  d(j).DataType = 'fixdt(0,3,1)';
        case 'backward', d(j).Scope = 'Input';  d(j).DataType = 'fixdt(0,2,1)';
        case 'pins',     d(j).Scope = 'Output'; d(j).DataType = 'fixdt(1,13,7)';
    end
end

% Root outport
op = [mdl '/pins'];
add_block('simulink/Sinks/Out1', op, 'Position', [400, 100, 430, 114]);
set_param(op, 'OutDataTypeStr', 'fixdt(1,13,7)', 'PortDimensions', '4', ...
    'SampleTime', '0.0078125');

add_line(mdl, 'strip/1', 'reorder/1');
add_line(mdl, 'origin/1', 'reorder/2');
add_line(mdl, 'backward/1', 'reorder/3');
add_line(mdl, 'reorder/1', 'pins/1');
set_param(mdl, 'SimulationCommand', 'update');
end
