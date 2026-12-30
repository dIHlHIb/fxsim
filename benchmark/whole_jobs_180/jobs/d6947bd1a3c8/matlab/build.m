function mdl = build()
%BUILD  Construct the three-lane energy / dark-bias packing design in memory.
%   Returns the name of the loaded Simulink model. Nothing is written to disk.
%
%   Arithmetic (all exact for the admissible input grid, which is n/128 mV):
%     d_i   = max(Light_i - Dark, 0)                     [mV]
%     A_i   = d_i (Range = 1) or d_i/2 (Range = 0)       [mV]
%     E_i   = A_i^2 / 8                                  [nJ]
%     qE_i  = round(E_i * 2^6)  in 0..511   (unsigned, 9 bits, I=3 -> step 1/64)
%     B     = 3/4 * (Dark - 4)                           [mV]
%     qB    = round(B * 2^6)    in -256..255 (signed, 9 bits, I=3 -> step 1/64)
%     EnergyBits = BiasBits = 9
%   Packet cost = 3*9 + 9 + 5 = 41 <= 42. Rounding error <= 1/128 on both payloads.
%   Fixed-step discrete, step 2^-7 s, purely combinational (no delay, no state).

mdl = 'energy_bias_pack';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

Ts = '0.0078125';
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '10', 'SingleTaskRateTransMsg', 'none');

% ---------------- root inports ----------------
inL = [mdl '/Light'];  inD = [mdl '/Dark'];  inR = [mdl '/Range'];
add_block('simulink/Sources/In1', inL, 'Port', '1', 'Position', [30 60 60 74]);
add_block('simulink/Sources/In1', inD, 'Port', '2', 'Position', [30 140 60 154]);
add_block('simulink/Sources/In1', inR, 'Port', '3', 'Position', [30 220 60 234]);
set_param(inL, 'OutDataTypeStr', 'fixdt(0,10,7)', 'PortDimensions', '[3]', 'SampleTime', Ts);
set_param(inD, 'OutDataTypeStr', 'fixdt(0,10,7)', 'PortDimensions', '1', 'SampleTime', Ts);
set_param(inR, 'OutDataTypeStr', 'fixdt(0,2,0)',  'PortDimensions', '1', 'SampleTime', Ts);

% ---------------- core logic: MATLAB Function block ----------------
fcnPath = [mdl '/Pack'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnPath, 'Position', [130 90 260 200]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnPath);
chart.Script = [ ...
'function [Energy, Bias, EnergyBits, BiasBits] = fcn(Light, Dark, Range)', newline, ...
'L = double(Light(:));', newline, ...
'D = double(Dark);', newline, ...
'R = double(Range);', newline, ...
'd = max(L - D, 0);', newline, ...
'if R >= 1', newline, ...
'    A = d;', newline, ...
'else', newline, ...
'    A = d / 2;', newline, ...
'end', newline, ...
'E = A.^2 / 8;', newline, ...
'Energy = min(max(round(E * 64), 0), 511);', newline, ...
'Bias = min(max(round(48 * (D - 4)), -256), 255);', newline, ...
'EnergyBits = 9;', newline, ...
'BiasBits = 9;', newline, ...
'end', newline];

add_line(mdl, 'Light/1', 'Pack/1', 'autorouting', 'on');
add_line(mdl, 'Dark/1',  'Pack/2', 'autorouting', 'on');
add_line(mdl, 'Range/1', 'Pack/3', 'autorouting', 'on');

% ---------------- output conversions (exact: values already integers) ----------------
cE = [mdl '/CastEnergy'];  cB = [mdl '/CastBias'];
cEB = [mdl '/CastEnergyBits'];  cBB = [mdl '/CastBiasBits'];
add_block('simulink/Signal Attributes/Data Type Conversion', cE,  'OutDataTypeStr', 'fixdt(0,13,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Position', [320 60 360 80]);
add_block('simulink/Signal Attributes/Data Type Conversion', cB,  'OutDataTypeStr', 'fixdt(1,13,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Position', [320 120 360 140]);
add_block('simulink/Signal Attributes/Data Type Conversion', cEB, 'OutDataTypeStr', 'fixdt(0,4,0)',  'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Position', [320 180 360 200]);
add_block('simulink/Signal Attributes/Data Type Conversion', cBB, 'OutDataTypeStr', 'fixdt(0,4,0)',  'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Position', [320 230 360 250]);
add_line(mdl, 'Pack/1', 'CastEnergy/1',     'autorouting', 'on');
add_line(mdl, 'Pack/2', 'CastBias/1',       'autorouting', 'on');
add_line(mdl, 'Pack/3', 'CastEnergyBits/1', 'autorouting', 'on');
add_line(mdl, 'Pack/4', 'CastBiasBits/1',   'autorouting', 'on');

% ---------------- root outports ----------------
outs = {'Energy', 'fixdt(0,13,0)', '[3]', 340; ...
        'Bias', 'fixdt(1,13,0)', '1', 400; ...
        'EnergyBits', 'fixdt(0,4,0)', '1', 460; ...
        'BiasBits', 'fixdt(0,4,0)', '1', 520};
srcs = {cE, cB, cEB, cBB};
for k = 1:4
    p = [mdl '/' outs{k,1}];
    add_block('simulink/Sinks/Out1', p, 'Port', num2str(k), 'Position', [420 outs{k,4} 450 outs{k,4}+14]);
    set_param(p, 'OutDataTypeStr', outs{k,2}, 'PortDimensions', outs{k,3}, 'SampleTime', Ts);
    [~, sn] = fileparts(srcs{k});
    add_line(mdl, [sn '/1'], [outs{k,1} '/1'], 'autorouting', 'on');
end

end
