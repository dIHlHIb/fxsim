function mdl = build()
% Carousel fill balance packet.
% Stateless discrete model, T = 0.0625 s, root ports:
%   In  Gross  fixdt(0,11,6) [3]   In  Tare fixdt(0,9,6) [3]
%   Out Total  fixdt(0,9,3)  [1]   Out Deviation fixdt(1,11,6) [3]
% Link budget: 9*1 + 11*3 = 42 bits.
% Algorithm (exact integer arithmetic on stored words, 1/64 g units):
%   m_i = max(g_i - t_i, 0)                  net words
%   M   = m_1 + m_2 + m_3                    total words (1/64 g)
%   Total word (1/8 g)   = floor((M + 4)/8)  round-half-up of M/8, err <= 1/16 g
%   Dev_i word (1/64 g)  = floor((3*m_i - M + 1)/3)  nearest integer to (3 m_i - M)/3,
%                          err <= 1/128 g
mdl = 'carousel_balance_packet';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StopTime', '10', 'SaveOutput', 'on', ...
    'ReturnWorkspaceOutputs', 'on');

% ---- Root inports
inG = [mdl '/Gross'];
add_block('simulink/Sources/In1', inG, 'Position', [30 40 60 54]);
set_param(inG, 'Port', '1', 'OutDataTypeStr', 'fixdt(0,11,6)', ...
    'PortDimensions', '[3]', 'SampleTime', '0.0625', 'SignalType', 'real');

inT = [mdl '/Tare'];
add_block('simulink/Sources/In1', inT, 'Position', [30 120 60 134]);
set_param(inT, 'Port', '2', 'OutDataTypeStr', 'fixdt(0,9,6)', ...
    'PortDimensions', '[3]', 'SampleTime', '0.0625', 'SignalType', 'real');

% ---- Calculation (MATLAB Function block, stateless)
calc = [mdl '/Calc'];
add_block('simulink/User-Defined Functions/MATLAB Function', calc, ...
    'Position', [160 50 330 130]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', calc);
chart.Script = sprintf([ ...
    'function [Total, Deviation] = Calc(Gross, Tare)\n' ...
    '%% Stateless. Gross, Tare: stored words / 64 (exact doubles).\n' ...
    'gw = double(Gross) * 64;\n' ...
    'tw = double(Tare) * 64;\n' ...
    'm = max(gw - tw, zeros(3, 1));\n' ...
    'M = sum(m);\n' ...
    'totWord = floor((M + 4) / 8);\n' ...
    'devWord = floor((3 * m - M + 1) / 3);\n' ...
    'Total = fi(totWord / 8, 0, 9, 3);\n' ...
    'Deviation = fi(devWord / 64, 1, 11, 6);\n']);
ins = chart.find('-isa', 'Stateflow.Data');
for k = 1:numel(ins)
    d = ins(k);
    switch d.Scope
        case 'Input'
            if strcmp(d.Name, 'Gross')
                d.DataType = 'fixdt(0,11,6)'; d.Props.Array.Size = '[3 1]';
            elseif strcmp(d.Name, 'Tare')
                d.DataType = 'fixdt(0,9,6)'; d.Props.Array.Size = '[3 1]';
            end
        case 'Output'
            if strcmp(d.Name, 'Total')
                d.DataType = 'fixdt(0,9,3)'; d.Props.Array.Size = '1';
            elseif strcmp(d.Name, 'Deviation')
                d.DataType = 'fixdt(1,11,6)'; d.Props.Array.Size = '[3 1]';
            end
    end
end

% ---- Root outports
outT = [mdl '/Total'];
add_block('simulink/Sinks/Out1', outT, 'Position', [400 60 430 74]);
set_param(outT, 'Port', '1', 'OutDataTypeStr', 'fixdt(0,9,3)', ...
    'PortDimensions', '[1]', 'SampleTime', '0.0625', 'SignalType', 'real');

outD = [mdl '/Deviation'];
add_block('simulink/Sinks/Out1', outD, 'Position', [400 110 430 124]);
set_param(outD, 'Port', '2', 'OutDataTypeStr', 'fixdt(1,11,6)', ...
    'PortDimensions', '[3]', 'SampleTime', '0.0625', 'SignalType', 'real');

% ---- Wiring
lg = add_line(mdl, 'Gross/1', 'Calc/1');
set_param(lg, 'Name', 'Gross');
lta = add_line(mdl, 'Tare/1', 'Calc/2');
set_param(lta, 'Name', 'Tare');
lt = add_line(mdl, 'Calc/1', 'Total/1');
set_param(lt, 'Name', 'Total');
ld = add_line(mdl, 'Calc/2', 'Deviation/1');
set_param(ld, 'Name', 'Deviation');
end
