function mdl = build()
% Print head recipe encoder: Stock (0..7) -> Dose and Skew stored integers
% plus fixed link widths. Self-contained model built in memory.
%   Dose : unsigned, DoseBits = 8, q = round(N/4)  (step 1/64 uL, I = 2)
%   Skew : signed,   SkewBits = 7, q = round(S/8)  (step 1/32 ms, I = 2)
%   Packet: 8 + 7 + 3 = 18 bits per tick (limit 19).
mdl = 'print_head_recipe';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625', 'StopTime', '10');

Ts = '0.015625';

% Root inport
add_block('simulink/Sources/In1', [mdl '/Stock'], 'Position', [30 60 60 74]);
set_param([mdl '/Stock'], 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', Ts, ...
    'PortDimensions', '1');

% Dose lookup: stored integers q = round(target/256 / (1/64))
doseTab = [0 18 40 56 80 125 164 226];
skewTab = [0 -15 4 33 1 -42 56 -28];

add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdl '/DoseLUT'], ...
    'Position', [130 40 200 80]);
set_param([mdl '/DoseLUT'], 'NumberOfTableDimensions', '1', ...
    'Table', mat2str(doseTab), 'TableDataTypeStr', 'fixdt(0,13,0)', ...
    'SampleTime', Ts);

add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdl '/SkewLUT'], ...
    'Position', [130 120 200 160]);
set_param([mdl '/SkewLUT'], 'NumberOfTableDimensions', '1', ...
    'Table', mat2str(skewTab), 'TableDataTypeStr', 'fixdt(1,13,0)', ...
    'SampleTime', Ts);

% Width readback constants
add_block('simulink/Sources/Constant', [mdl '/DoseBitsConst'], 'Position', [130 200 170 220]);
set_param([mdl '/DoseBitsConst'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'SampleTime', Ts);
add_block('simulink/Sources/Constant', [mdl '/SkewBitsConst'], 'Position', [130 250 170 270]);
set_param([mdl '/SkewBitsConst'], 'Value', '7', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'SampleTime', Ts);

% Root outports
names = {'Dose', 'Skew', 'DoseBits', 'SkewBits'};
types = {'fixdt(0,13,0)', 'fixdt(1,13,0)', 'fixdt(0,4,0)', 'fixdt(0,4,0)'};
for i = 1:4
    add_block('simulink/Sinks/Out1', [mdl '/' names{i}], ...
        'Position', [300 60 + 60*(i-1) 330 74 + 60*(i-1)]);
    set_param([mdl '/' names{i}], 'OutDataTypeStr', types{i}, 'SampleTime', Ts, ...
        'PortDimensions', '1');
end

% Wiring
add_line(mdl, 'Stock/1', 'DoseLUT/1');
add_line(mdl, 'Stock/1', 'SkewLUT/1');
add_line(mdl, 'DoseLUT/1', 'Dose/1');
add_line(mdl, 'SkewLUT/1', 'Skew/1');
add_line(mdl, 'DoseBitsConst/1', 'DoseBits/1');
add_line(mdl, 'SkewBitsConst/1', 'SkewBits/1');
end
