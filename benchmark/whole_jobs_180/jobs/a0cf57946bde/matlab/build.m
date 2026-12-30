function mdl = build()
% BUILD  Scale-bridge monitor: balance and heat words with static bit allocation.
%   Returns the name of the loaded Simulink model.
%
%   Chosen allocation: balanceBits = 9 (signed, decode raw/2^5),
%                      heatBits    = 9 (unsigned, decode raw/2^6).
%   Total transmitted payload = 18 bits per tick.
%
%   Arithmetic: legA/legB are on a 1/64 V grid, so with m = 64*legA and
%   n = 64*legB (integers) the exact targets scaled to the raw grids are
%     balance raw = round_half_up( (3*(m-n) + 20) / 8 )
%     heat raw    = round_half_up( (m^2 + n^2 + 256) / 512 )
%   computed exactly in double precision (all intermediates are integers
%   far below 2^53), then saturated to the chosen widths.

mdl = 'scale_bridge_monitor';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625', 'StopTime', 'inf');

Ts = '0.015625';
rowY = 60;

% ---- root inports ----
inNames = {'legA', 'legB'};
for k = 1:2
    p = [m_pos(40, rowY + (k-1)*70)];
    b = [mdl '/' inNames{k}];
    add_block('built-in/Inport', b, 'Position', p);
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', 'fixdt(1,11,6)', ...
        'SampleTime', Ts);
end

% ---- single MATLAB Function block computing the four outputs ----
fb = [mdl '/Bridge'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, ...
    'Position', [200 50 420 200]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
chart.Script = bridgeScript();

% chart data: inputs inherit their types from the Simulink inports;
% outputs carry the exact physical types of the root outports.
d = chart.find('-isa', 'Stateflow.Data');
for i = 1:numel(d)
    d(i).Props.Array.Size = '1';
    switch d(i).Name
        case 'legA', d(i).Scope = 'Input';  d(i).DataType = 'fixdt(1,11,6)';
        case 'legB', d(i).Scope = 'Input';  d(i).DataType = 'fixdt(1,11,6)';
        case 'balance',     d(i).Scope = 'Output'; d(i).DataType = 'fixdt(1,15,0)';
        case 'heat',        d(i).Scope = 'Output'; d(i).DataType = 'fixdt(0,15,0)';
        case 'balanceBits', d(i).Scope = 'Output'; d(i).DataType = 'fixdt(0,5,0)';
        case 'heatBits',    d(i).Scope = 'Output'; d(i).DataType = 'fixdt(0,5,0)';
    end
end

% ---- root outports, constant-type ports ----
outNames = {'balance', 'heat', 'balanceBits', 'heatBits'};
outTypes = {'fixdt(1,15,0)', 'fixdt(0,15,0)', 'fixdt(0,5,0)', 'fixdt(0,5,0)'};
for k = 1:4
    b = [mdl '/' outNames{k}];
    add_block('built-in/Outport', b, 'Position', m_pos(560, rowY + (k-1)*70));
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', outTypes{k}, ...
        'SampleTime', Ts);
end

% ---- wiring ----
ln = add_line(mdl, 'legA/1', 'Bridge/1', 'autorouting', 'on');
set_param(ln, 'Name', 'legA');
ln = add_line(mdl, 'legB/1', 'Bridge/2', 'autorouting', 'on');
set_param(ln, 'Name', 'legB');
for k = 1:4
    ln = add_line(mdl, sprintf('Bridge/%d', k), [outNames{k} '/1'], 'autorouting', 'on');
    set_param(ln, 'Name', outNames{k});
end

end

function p = m_pos(x, y)
p = [x y x+60 y+30];
end

function s = bridgeScript()
s = sprintf([ ...
'function [balance, heat, balanceBits, heatBits] = fcn(legA, legB)\n' ...
'%% Exact integer arithmetic in double (all values far below 2^53).\n' ...
'%% legA/legB are on the 1/64 V grid: m = 64*legA, n = 64*legB.\n' ...
'm = double(legA) * 64;\n' ...
'n = double(legB) * 64;\n' ...
'\n' ...
'%% balance: raw = round_half_up(2^5 * (3(a-b)/4 + 1/16))\n' ...
'%%          = floor((3*(m-n) + 20) / 8), saturate to signed 9 bits\n' ...
'rb = floor((3 * (m - n) + 20) / 8);\n' ...
'rb = min(max(rb, -256), 255);\n' ...
'\n' ...
'%% heat: raw = round_half_up(2^6 * (a^2 + b^2)/8)\n' ...
'%%      = floor((m^2 + n^2 + 256) / 512), saturate to unsigned 9 bits\n' ...
'rh = floor((m * m + n * n + 256) / 512);\n' ...
'rh = min(max(rh, 0), 511);\n' ...
'\n' ...
'balance = fi(rb, 1, 15, 0);\n' ...
'heat = fi(rh, 0, 15, 0);\n' ...
'balanceBits = fi(9, 0, 5, 0);\n' ...
'heatBits = fi(9, 0, 5, 0);\n' ...
'end\n']);
end
