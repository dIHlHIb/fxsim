function mdlName = build()
%BUILD Construct the detent encoder model in memory and return its name.
%   Root Inport : detent  fixdt(0,4,0)   scalar, Ts 0.25
%   Root Outport: shift     fixdt(1,15,0) raw signed focus code, w = 8
%                 dwell     fixdt(0,15,0) raw unsigned exposure code, w = 7
%                 shiftBits fixdt(0,5,0)  constant 8
%                 dwellBits fixdt(0,5,0)  constant 7
%   Raw codes come from exact direct lookup tables (one entry per detent 0..15).
%   Service detents 12..15 map to zero shift and zero dwell.

mdlName = 'slide_detent_encoder';
if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);
Ts = '0.25';

% Solver: fixed-step discrete at the listed period
set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);

% Shift table: round(focus/4) saturated to int8 (w = 8, scale 2^5 on focus/128)
shiftTab = [0 -32 16 55 -75 3 101 -119 48 -14 87 22 0 0 0 0];
% Dwell table: round(exposure/4) saturated to uint7 (w = 7, scale 2^4 on exposure/64)
dwellTab = [16 32 24 18 61 46 13 97 54 40 119 29 0 0 0 0];

% Root inport
b = add_block('simulink/Sources/In1', [mdlName '/detent'], 'Position', [30 80 60 94]);
set_param(b, 'OutDataTypeStr', 'fixdt(0,4,0)', 'SampleTime', Ts, 'PortDimensions', '1');

% Direct lookup tables
ls = add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdlName '/shift_lut'], ...
    'Position', [120 30 200 60]);
set_param(ls, 'NumberOfTableDimensions', '1', 'Table', mat2str(shiftTab), 'TableDataTypeStr', 'fixdt(1,15,0)', 'SampleTime', Ts);
ld = add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdlName '/dwell_lut'], ...
    'Position', [120 110 200 140]);
set_param(ld, 'NumberOfTableDimensions', '1', 'Table', mat2str(dwellTab), 'TableDataTypeStr', 'fixdt(0,15,0)', 'SampleTime', Ts);

% Constant allocations
cs = add_block('simulink/Sources/Constant', [mdlName '/shiftBits_const'], ...
    'Position', [120 190 160 210]);
set_param(cs, 'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);
cd = add_block('simulink/Sources/Constant', [mdlName '/dwellBits_const'], ...
    'Position', [120 240 160 260]);
set_param(cd, 'Value', '7', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);

% Root outports in the required order
outs = {'shift','dwell','shiftBits','dwellBits'};
types = {'fixdt(1,15,0)','fixdt(0,15,0)','fixdt(0,5,0)','fixdt(0,5,0)'};
srcs  = {ls, ld, cs, cd};
for k = 1:4
    o = add_block('simulink/Sinks/Out1', [mdlName '/' outs{k}], ...
        'Position', [260 30+80*(k-1) 290 44+80*(k-1)]);
    set_param(o, 'OutDataTypeStr', types{k}, 'SampleTime', Ts, 'PortDimensions', '1');
    add_line(mdlName, [get_param(srcs{k}, 'Name') '/1'], [outs{k} '/1']);
end

% Detent fan-out to both lookups
add_line(mdlName, 'detent/1', 'shift_lut/1');
add_line(mdlName, 'detent/1', 'dwell_lut/1');
end
