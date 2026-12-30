function mdl = build()
%BUILD  Stitching recipe lookup: 8 recipes -> Shift, Dwell, ShiftBits, TimeBits.
%   Returns the name of the loaded Simulink model (not saved to disk).
%
%   Word lengths: ShiftBits = 10 (signed, 3 integer bits incl. sign, 7 fraction bits)
%                 TimeBits  = 9  (unsigned, 4 integer bits, 5 fraction bits)
%   Cost = 8*10 + 8*9 = 152 <= 159.
%   Stored entries are the rounded (ties toward +inf) values, computed exactly:
%     Shift_r = round(-drift_r/256 * 2^7) / 2^7
%     Dwell_r = round((12.5 - overhead_r/256) * 2^5) / 2^5
%   Every entry is exactly representable in the output types (no saturation occurs).

mdl = 'stitch_recipe';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);

% ---- Table data (index = Recipe) --------------------------------------
drift = [0, -256, 128, 4, -98, 66, -767, 513];       % 1/256 mm counts
ovh   = [384, 768, 256, 8, 260, 1573, 223, 899];     % 1/256 ms counts
shiftTab = zeros(1,8); dwellTab = zeros(1,8);
for r = 1:8
    shiftTab(r) = roundTiesUp(-drift(r)/256 * 2^7) / 2^7;
    dwellTab(r) = roundTiesUp((12.5 - ovh(r)/256) * 2^5) / 2^5;
end
shiftBits = 10; timeBits = 9;

typeRecipe = 'fixdt(0,5,1)';
typeShift  = 'fixdt(1,14,10)';
typeDwell  = 'fixdt(0,15,10)';
typeWidth  = 'fixdt(0,6,1)';
per = '0.5';

% ---- Root inport -------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/Recipe'], 'Position', [30 60 60 74]);
set_param([mdl '/Recipe'], 'OutDataTypeStr', typeRecipe, 'SampleTime', per, ...
    'PortDimensions', '1');

% ---- Selection: 4 multiport switches, zero-based index on Recipe ----------
outNames = {'Shift','Dwell','ShiftBits','TimeBits'};
outTypes = {typeShift, typeDwell, typeWidth, typeWidth};
outVals  = {shiftTab, dwellTab, shiftBits*ones(1,8), timeBits*ones(1,8)};
yPos = [40 160 280 400];
for k = 1:4
    sw = [mdl '/Sel_' outNames{k}];
    add_block('simulink/Signal Routing/Multiport Switch', sw, ...
        'Position', [200 yPos(k) 230 yPos(k)+100]);
    set_param(sw, 'Inputs', '8', 'DataPortOrder', 'Zero-based', ...
        'SampleTime', per);
    add_line(mdl, 'Recipe/1', ['Sel_' outNames{k} '/1'], 'autorouting', 'on');
    for r = 1:8
        cn = sprintf('%s_C%d', outNames{k}, r-1);
        add_block('simulink/Sources/Constant', [mdl '/' cn], ...
            'Position', [60 yPos(k)+(r-1)*12 100 yPos(k)+(r-1)*12+10]);
        v = outVals{k}(r);
        set_param([mdl '/' cn], 'Value', sprintf('%.17g', v), ...
            'OutDataTypeStr', outTypes{k}, 'SampleTime', per);
        add_line(mdl, [cn '/1'], ['Sel_' outNames{k} '/' num2str(r+1)], ...
            'autorouting', 'on');
    end
    add_block('simulink/Sinks/Out1', [mdl '/' outNames{k}], ...
        'Position', [280 yPos(k)+40 310 yPos(k)+54]);
    set_param([mdl '/' outNames{k}], 'Port', num2str(k), ...
        'OutDataTypeStr', outTypes{k}, 'SampleTime', per, 'PortDimensions', '1');
    add_line(mdl, ['Sel_' outNames{k} '/1'], [outNames{k} '/1'], 'autorouting', 'on');
end

% ---- Solver: fixed-step discrete at the port period ----------------------
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', per, 'StopTime', '10', 'SaveOutput', 'off', ...
    'SaveTime', 'off', 'ReturnWorkspaceOutputs', 'off');
end

function y = roundTiesUp(x)
% nearest integer, ties toward +inf (x is an exact dyadic rational here)
y = floor(x + 0.5);
end
