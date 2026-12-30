function mdl = build()
% BUILD  Tote-return audit: last-three-accepted-returns window on a carousel.
%   Returns the name of the loaded, in-memory discrete model (no files written).
mdl = 'tote_audit';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10', ...
    'SaveFormat', 'Dataset', 'SaveOutput', 'on');

% ---- root inports -------------------------------------------------------
inT = add_block('simulink/Sources/In1', [mdl '/Tag'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', '0.25', 'PortDimensions', '1');
inA = add_block('simulink/Sources/In1', [mdl '/Action'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(0,2,0)', 'SampleTime', '0.25', 'PortDimensions', '1');
set_param(inT, 'Position', [30 40 60 54]);
set_param(inA, 'Position', [30 120 60 134]);

% ---- input conversions to uint8 (exact, values are in range) -----------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToU8_Tag'], ...
    'OutDataTypeStr', 'uint8', 'Position', [100 40 140 54]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToU8_Action'], ...
    'OutDataTypeStr', 'uint8', 'Position', [100 120 140 134]);

% ---- audit logic --------------------------------------------------------
add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/Audit'], ...
    'Position', [200 60 340 140]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', [mdl '/Audit']);
body = {
    'persistent h1 h2 h3 cnt';
    'if isempty(cnt)';
    '    h1 = uint8(0); h2 = uint8(0); h3 = uint8(0); cnt = uint8(0);';
    'end';
    'age = uint8(0);';
    'evicted = uint8(0);';
    'if action == 1 || action == 3';
    '    % Age from history before this tick, newest first';
    '    if cnt >= 1 && tag == h1';
    '        age = uint8(1);';
    '    elseif cnt >= 2 && tag == h2';
    '        age = uint8(2);';
    '    elseif cnt >= 3 && tag == h3';
    '        age = uint8(3);';
    '    end';
    'end';
    'if action == 1';
    '    if cnt == 3';
    '        evicted = h3;';
    '    end';
    '    h3 = h2; h2 = h1; h1 = tag;';
    '    if cnt < 3';
    '        cnt = cnt + 1;';
    '    end';
    'elseif action == 2';
    '    h1 = uint8(0); h2 = uint8(0); h3 = uint8(0); cnt = uint8(0);';
    'end';
};
ch.Script = strjoin(body, newline);
defs = ch.find('-isa', 'Stateflow.Data');
for k = 1:numel(defs)
    if ~any(strcmp(defs(k).Name, {'tag','action','age','evicted'}))
        delete(defs(k));
    end
end
setData(ch, 'tag',    'Input',  1, 'uint8');
setData(ch, 'action', 'Input',  2, 'uint8');
setData(ch, 'age',    'Output', 1, 'uint8');
setData(ch, 'evicted','Output', 2, 'uint8');
set_param(mdl, 'SimulationCommand', 'update');

% ---- outputs --------------------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToAge'], ...
    'OutDataTypeStr', 'fixdt(0,3,0)', 'Position', [400 50 440 64]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToEvicted'], ...
    'OutDataTypeStr', 'fixdt(0,6,0)', 'Position', [400 110 440 124]);
add_block('simulink/Sinks/Out1', [mdl '/Age'], 'Port', '1', ...
    'Position', [500 50 530 64]);
add_block('simulink/Sinks/Out1', [mdl '/Evicted'], 'Port', '2', ...
    'Position', [500 110 530 124]);

% ---- wiring ---------------------------------------------------------------
add_line(mdl, 'Tag/1', 'ToU8_Tag/1');
add_line(mdl, 'Action/1', 'ToU8_Action/1');
add_line(mdl, 'ToU8_Tag/1', 'Audit/1');
add_line(mdl, 'ToU8_Action/1', 'Audit/2');
add_line(mdl, 'Audit/1', 'ToAge/1');
add_line(mdl, 'Audit/2', 'ToEvicted/1');
add_line(mdl, 'ToAge/1', 'Age/1');
add_line(mdl, 'ToEvicted/1', 'Evicted/1');
end

function setData(ch, name, scope, port, typ)
d = ch.find('-isa', 'Stateflow.Data', 'Name', name);
if isempty(d)
    d = Stateflow.Data(ch);
    d.Name = name;
end
d.Scope = scope;
d.Port = port;
d.DataType = typ;
end
