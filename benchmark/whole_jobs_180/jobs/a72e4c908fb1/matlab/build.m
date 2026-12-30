function modelName = build()
%BUILD Construct the packing-cell residual router model in memory.
%   Returns the name of the loaded Simulink model. No stimulus is included.

modelName = 'pack_route';
if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);
load_system(modelName);

% Solver: discrete fixed step at the 0.125 s checker tick
set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StartTime', '0', 'StopTime', 'inf');
set_param(modelName, 'SaveFormat', 'Array', 'SaveOutput', 'on', 'SaveTime', 'on');

inT  = 'fixdt(1,13,4)';
outR = 'fixdt(1,13,4)';
outS = 'fixdt(1,5,0)';

names = {'pre', 'post', 'audit'};
for k = 1:3
    b = [modelName '/' names{k}];
    add_block('simulink/Sources/In1', b, 'Position', [30, 40 + 60*(k-1), 60, 54 + 60*(k-1)]);
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', inT, 'SampleTime', '0.125', ...
        'PortDimensions', '1', 'Interpolate', 'off');
end

fcnBlk = [modelName '/Router'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, ...
    'Position', [150, 40, 290, 200]);

rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
chart.Script = sprintf([ ...
    'function [residual, route] = router(pre, post, audit)\n' ...
    'd = double(pre) - double(post);\n' ...
    'if abs(d) <= 0.75\n' ...
    '    r = max(double(pre), double(post));\n' ...
    'else\n' ...
    '    r = double(audit);\n' ...
    'end\n' ...
    'residual = fi(r, 1, 13, 4);\n' ...
    'if r < -1\n' ...
    '    s = -1;\n' ...
    'elseif r > 1\n' ...
    '    s = 1;\n' ...
    'else\n' ...
    '    s = 0;\n' ...
    'end\n' ...
    'route = fi(s, 1, 5, 0);\n']);

ins = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Input');
outs = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Output');
for k = 1:numel(ins)
    ins(k).Props.Type.Method = 'Expression';
    ins(k).Props.Type.Expression = inT;
end
for k = 1:numel(outs)
    if strcmp(outs(k).Name, 'route')
        outs(k).Props.Type.Method = 'Expression';
        outs(k).Props.Type.Expression = outS;
    else
        outs(k).Props.Type.Method = 'Expression';
        outs(k).Props.Type.Expression = outR;
    end
end

add_line(modelName, 'pre/1', 'Router/1');
add_line(modelName, 'post/1', 'Router/2');
add_line(modelName, 'audit/1', 'Router/3');

outNames = {'residual', 'route'};
for k = 1:2
    b = [modelName '/' outNames{k}];
    add_block('simulink/Sinks/Out1', b, 'Position', [360, 60 + 80*(k-1), 390, 74 + 80*(k-1)]);
    if k == 1
        dt = outR;
    else
        dt = outS;
    end
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', dt, 'SampleTime', '0.125', ...
        'PortDimensions', '1');
    add_line(modelName, ['Router/' num2str(k)], [outNames{k} '/1']);
end

end
