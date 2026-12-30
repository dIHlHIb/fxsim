function mdlName = build()
% Concentration controller with integral hold (dye bath).
% Root ports as specified in task.md. Control law is one MATLAB Function block
% with a persistent integral held as integers in 1/32 drive-unit steps. It is
% fed directly by the root inports and drives the root outports, with no
% added latency and no extra sample delay.
mdlName = 'dye_bath_integral_ctrl';
if bdIsLoaded(mdlName), close_system(mdlName, 0); end
new_system(mdlName);
set_param(mdlName, 'SolverMode', 'SingleTasking', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StartTime', '0');

pIn = {'target', 'fixdt(0,11,5)', 1; 'reading', 'fixdt(0,11,5)', 2; 'mode', 'fixdt(0,4,1)', 3};
for k = 1:size(pIn, 1)
    b = [mdlName '/' pIn{k,1}];
    add_block('simulink/Sources/In1', b, 'Port', num2str(pIn{k,3}), ...
        'Position', [30, 40 + 70*(k-1), 60, 54 + 70*(k-1)]);
    set_param(b, 'OutDataTypeStr', pIn{k,2}, 'SampleTime', '0.5', ...
        'PortDimensions', '1');
end

fcn = [mdlName '/control'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcn, ...
    'Position', [150, 40, 300, 160]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcn);
fcnLines = {
    'function [drive, trim, veto] = control_fcn(target, reading, mode)'
    '% Units of 1/32 drive unit throughout (integers). Integral I is retained.'
    'persistent I'
    'if isempty(I)'
    '    I = int32(0);'
    'end'
    'Tg = int32(round(double(target) * 32));'
    'Rd = int32(round(double(reading) * 32));'
    'E  = Tg - Rd;                                  % error e in 1/32 units'
    'P  = int32(floor(double(E) / 2));              % P = e/2 rounded down'
    'inc = int32(floor(double(E) / 8));             % e/8 rounded down'
    'm  = double(mode);'
    ''
    'vt = 0;'
    'if m == 2'
    '    % reset: integral and all outputs zero on this tick'
    '    I = int32(0);'
    '    dr = 0;'
    '    tr = 0;'
    'elseif m == 1'
    '    % integral hold: retain I, recompute proportional response normally'
    '    dr = double(max(min(P + I, 256), -256)) / 32;'
    '    tr = double(I) / 32;'
    'elseif m == 0'
    '    % automatic: trial integral clipped to [-6,6] = [-192,192] (1/32 units)'
    '    trial = max(min(I + inc, 192), -192);'
    '    if (E > 0 && P + trial > 256) || (E < 0 && P + trial < -256)'
    '        vt = 1;                    % rejected: retain previous integral'
    '    else'
    '        I = trial;'
    '    end'
    '    dr = double(max(min(P + I, 256), -256)) / 32;'
    '    tr = double(I) / 32;'
    'else'
    '    % undefined mode index: treat as reset (safe state)'
    '    I = int32(0);'
    '    dr = 0;'
    '    tr = 0;'
    'end'
    'drive = fi(dr, 1, 11, 5);'
    'trim = fi(tr, 1, 11, 5);'
    'veto = fi(vt, 0, 2, 1);'
    'end'
    };
ch.Script = strjoin(fcnLines, newline);
dataSpec = {'target', 'Input', 'fixdt(0,11,5)'; 'reading', 'Input', 'fixdt(0,11,5)'; ...
    'mode', 'Input', 'fixdt(0,4,1)'; 'drive', 'Output', 'fixdt(1,11,5)'; ...
    'trim', 'Output', 'fixdt(1,11,5)'; 'veto', 'Output', 'fixdt(0,2,1)'};
allData = ch.find('-isa', 'Stateflow.Data');
for k = 1:size(dataSpec, 1)
    for j = 1:numel(allData)
        if strcmp(allData(j).Name, dataSpec{k,1})
            allData(j).DataType = dataSpec{k,3};
        end
    end
end

pOut = {'drive', 'fixdt(1,11,5)', 1; 'trim', 'fixdt(1,11,5)', 2; 'veto', 'fixdt(0,2,1)', 3};
for k = 1:size(pOut, 1)
    b = [mdlName '/' pOut{k,1}];
    add_block('simulink/Sinks/Out1', b, 'Port', num2str(pOut{k,3}), ...
        'Position', [400, 40 + 70*(k-1), 430, 54 + 70*(k-1)]);
    set_param(b, 'OutDataTypeStr', pOut{k,2}, 'SampleTime', '0.5', 'PortDimensions', '1');
end

for k = 1:3
    add_line(mdlName, [pIn{k,1} '/1'], ['control/' num2str(k)], 'autorouting', 'on');
    add_line(mdlName, ['control/' num2str(k)], [pOut{k,1} '/1'], 'autorouting', 'on');
end
end
