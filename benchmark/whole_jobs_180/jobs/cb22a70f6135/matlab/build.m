function name = build()
% Curing-lamp recipe selector.
% Word lengths: dwell D = 8 bits (F = 5), current A = 9 bits (F = 5).
% Codes are round-half-up( entry/128 * 2^5 ) = round-half-up( entry/4 ).
% Wire budget: 2*8 + 9 + 2*5 = 35 <= 36.
name = 'curing_recipe_select';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);

Ts = '0.25';
dwellTable = '[32 128 64 81 191 51 207 12]';
currentTable = '[64 216 256 179 250 284 425 484]';

% root inport
inp = [name '/recipe'];
add_block('simulink/Sources/In1', inp, 'Port', '1', ...
    'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'SampleTime', Ts, 'Position', [30 60 60 74]);

% dwell code lookup
lkD = [name '/dwellLookup'];
add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', lkD, ...
    'NumberOfTableDimensions', '1', 'Table', dwellTable, 'TableDataTypeStr', 'fixdt(0,15,0)', ...
    'Position', [120 40 200 80]);

lkC = [name '/currentLookup'];
add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', lkC, ...
    'NumberOfTableDimensions', '1', 'Table', currentTable, 'TableDataTypeStr', 'fixdt(0,15,0)', ...
    'Position', [120 110 200 150]);

% width declarations
cD = [name '/dwellBitsConst'];
add_block('simulink/Sources/Constant', cD, 'Value', '8', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts, ...
    'Position', [120 190 160 210]);
cC = [name '/currentBitsConst'];
add_block('simulink/Sources/Constant', cC, 'Value', '9', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts, ...
    'Position', [120 230 160 250]);

% root outports
outNames = {'dwellCode','currentCode','dwellBits','currentBits'};
for k = 1:4
    o = [name '/' outNames{k}];
    add_block('simulink/Sinks/Out1', o, 'Port', num2str(k), ...
        'Position', [300 40+60*k 330 54+60*k]);
    if k <= 2
        set_param(o, 'OutDataTypeStr', 'fixdt(0,15,0)');
    else
        set_param(o, 'OutDataTypeStr', 'fixdt(0,5,0)');
    end
end

add_line(name, 'recipe/1', 'dwellLookup/1', 'autorouting', 'on');
add_line(name, 'recipe/1', 'currentLookup/1', 'autorouting', 'on');
add_line(name, 'dwellLookup/1', 'dwellCode/1', 'autorouting', 'on');
add_line(name, 'currentLookup/1', 'currentCode/1', 'autorouting', 'on');
add_line(name, 'dwellBitsConst/1', 'dwellBits/1', 'autorouting', 'on');
add_line(name, 'currentBitsConst/1', 'currentBits/1', 'autorouting', 'on');

% fixed-step discrete configuration
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StartTime', '0', 'StopTime', '10');
end
